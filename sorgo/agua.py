"""Demanda hídrica do sorgo granífero por dia após a emergência (DAE).

Método: ETc = Kc × ETo (FAO-56, Allen et al., 1998), com:

- ETo diária do local: Penman-Monteith FAO-56 calculada com dados da NASA POWER
  (Tmax, Tmin, umidade relativa, vento a 2 m e radiação solar), ou ETo pronta lida de CSV
  (ex.: BR-DWGD/DataClimaBR de Xavier et al., estação INMET, estação da fazenda);
- Kc em segmentos (FAO-56): inicial constante, sobe no desenvolvimento, constante na fase
  intermediária e cai na fase final. Valores para sorgo granífero da FAO (Land & Water,
  "Sorghum"): 0,4 inicial, 1,0–1,15 intermediária, 0,55 no fim;
- datas dos estádios de cada híbrido a partir do catálogo (florescimento e emissão da panícula)
  e das premissas abaixo, as mesmas da aba Agua_DAE da planilha de híbridos.

Tudo aqui é estimativa. Cada premissa está em `Premissas`, com a origem, e pode ser alterada.
"""
from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean

import requests

from sorgo.chuva import NASA_URL, PRIMEIRO_ANO_NASA, _mesmo_dia, _quantil

MAX_FALHAS_POR_ANO = 3
PARAMETROS_NASA = ["T2M_MAX", "T2M_MIN", "RH2M", "WS2M", "ALLSKY_SFC_SW_DWN"]


# ------------------------------------------------------------------ premissas
@dataclass
class Premissas:
    """Premissas da linha do tempo e do Kc. Todas editáveis; a origem está ao lado de cada uma."""
    # Estádios 1–3: DAE do Kansas (K-State MF3234, pontos médios) em escala proporcional ao
    # florescimento do híbrido. Florescimento de referência = estádio 3 (35) + 32,5 dias
    # (K-State C687: florescimento 30–35 dias após a diferenciação do ponto de crescimento).
    ref_estadio1: float = 15.0      # MF3234: 10–20 DAE
    ref_estadio2: float = 22.5      # MF3234: 20–25 DAE
    ref_estadio3: float = 35.0      # MF3234: 30–40 DAE
    ref_florescimento: float = 67.5
    estadio4_antes_emissao: float = 5.0       # hipótese definida pelo usuário
    emborrachamento_antes_flor: float = 12.5  # derivado de MF3234 + C687 (pontos médios)
    pastoso_apos_flor: float = 11.0           # K-State MF2174: 34 − 23 dias até a maturidade
    maturidade_apos_flor: float = 34.0        # K-State MF2174, Tabela 5 (meio florescimento)
    fracao_leitoso: float = 0.5               # hipótese: sem fonte para o DAE do grão leitoso
    # Sem fonte: valor de partida para ligar a data de semeadura ao DAE. Ajuste ao local/ano.
    dias_semeadura_emergencia: int = 5
    # Kc FAO para sorgo granífero; intermediário = ponto médio de 1,0–1,15.
    kc_ini: float = 0.40
    kc_mid: float = 1.075
    kc_end: float = 0.55


# ------------------------------------------------------------------ fenologia
@dataclass
class Fenologia:
    florescimento: float
    emissao: float
    estadio1: float
    estadio2: float
    estadio3: float
    estadio4: float
    estadio5: float      # emborrachamento
    espigamento: float   # = emissão da panícula do catálogo
    leitoso: float
    pastoso: float       # estádio 7
    maturidade: float    # estádio 9

    def marcos(self) -> list[tuple[str, float]]:
        return [("Emergência (est. 0)", 0.0), ("3 folhas (est. 1)", self.estadio1),
                ("5 folhas (est. 2)", self.estadio2), ("Diferenciação (est. 3)", self.estadio3),
                ("Folha-bandeira (est. 4)", self.estadio4), ("Emborrachamento (est. 5)", self.estadio5),
                ("Espigamento", self.espigamento), ("Grão leitoso", self.leitoso),
                ("Grão pastoso (est. 7)", self.pastoso), ("Maturidade fisiológica (est. 9)", self.maturidade)]

    def periodos(self) -> list[tuple[str, float, float]]:
        m = self.marcos()
        nomes = ["Est. 0 → 1", "Est. 1 → 2", "Est. 2 → 3", "Est. 3 → 4", "Est. 4 → 5",
                 "Emborrachamento → espigamento", "Espigamento → grão leitoso",
                 "Grão leitoso → grão pastoso", "Grão pastoso → maturidade"]
        return [(n, m[i][1], m[i + 1][1]) for i, n in enumerate(nomes)]


def fenologia(florescimento: float, emissao: float, p: Premissas | None = None) -> Fenologia:
    """Linha do tempo em DAE. florescimento e emissao: dias após a emergência (média do catálogo)."""
    p = p or Premissas()
    if florescimento <= 0 or emissao <= 0:
        raise ValueError("Florescimento e emissão da panícula precisam ser maiores que zero.")
    f = florescimento / p.ref_florescimento
    esp = emissao
    past = florescimento + p.pastoso_apos_flor
    fen = Fenologia(
        florescimento, emissao,
        p.ref_estadio1 * f, p.ref_estadio2 * f, p.ref_estadio3 * f,
        emissao - p.estadio4_antes_emissao, florescimento - p.emborrachamento_antes_flor,
        esp, esp + p.fracao_leitoso * (past - esp), past, florescimento + p.maturidade_apos_flor)
    datas = [d for _, d in fen.marcos()]
    if any(b <= a for a, b in zip(datas, datas[1:])):
        seq = ", ".join(f"{n} {d:.1f}" for n, d in fen.marcos())
        raise ValueError(f"Estádios fora de ordem com estas premissas ({seq}). Revise as premissas.")
    return fen


def kc(dae: float, fen: Fenologia, p: Premissas | None = None) -> float:
    """Kc em segmentos (FAO-56). Fases FAO encaixadas nos estádios (hipótese):
    inicial = emergência → est. 2; desenvolvimento = est. 2 → emborrachamento (máxima área foliar,
    MF3234); intermediária = emborrachamento → grão pastoso; final = grão pastoso → maturidade.
    Fora do ciclo (antes da emergência ou depois da maturidade) = 0."""
    p = p or Premissas()
    if dae < 0 or dae >= fen.maturidade:
        return 0.0
    if dae < fen.estadio2:
        return p.kc_ini
    if dae < fen.estadio5:
        return p.kc_ini + (p.kc_mid - p.kc_ini) * (dae - fen.estadio2) / (fen.estadio5 - fen.estadio2)
    if dae < fen.pastoso:
        return p.kc_mid
    return p.kc_mid + (p.kc_end - p.kc_mid) * (dae - fen.pastoso) / (fen.maturidade - fen.pastoso)


# ------------------------------------------------------------------ ETo Penman-Monteith FAO-56
def _es(t: float) -> float:
    return 0.6108 * math.exp(17.27 * t / (t + 237.3))


def eto_pm(tmax: float, tmin: float, rs: float, u2: float, lat: float, altitude: float, dia: date,
           ur_media: float | None = None, ea: float | None = None) -> float:
    """ETo diária (mm/dia), FAO-56 eq. 6. rs em MJ/m²/dia, u2 em m/s, lat em graus, altitude em m.
    Pressão real de vapor: `ea` (kPa) se informada; senão pela UR média (FAO-56 eq. 19)."""
    t = (tmax + tmin) / 2
    delta = 4098 * _es(t) / (t + 237.3) ** 2
    pres = 101.3 * ((293 - 0.0065 * altitude) / 293) ** 5.26
    gama = 0.665e-3 * pres
    es = (_es(tmax) + _es(tmin)) / 2
    if ea is None:
        if ur_media is None:
            raise ValueError("Informe a umidade relativa média ou a pressão real de vapor.")
        ea = ur_media / 100 * es
    j = dia.timetuple().tm_yday
    phi = math.radians(lat)
    dr = 1 + 0.033 * math.cos(2 * math.pi * j / 365)
    dec = 0.409 * math.sin(2 * math.pi * j / 365 - 1.39)
    ws = math.acos(max(-1.0, min(1.0, -math.tan(phi) * math.tan(dec))))
    ra = 24 * 60 / math.pi * 0.0820 * dr * (ws * math.sin(phi) * math.sin(dec)
                                            + math.cos(phi) * math.cos(dec) * math.sin(ws))
    rso = (0.75 + 2e-5 * altitude) * ra
    rns = 0.77 * rs
    sigma = 4.903e-9
    razao = min(rs / rso, 1.0) if rso > 0 else 1.0
    rnl = (sigma * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2
           * (0.34 - 0.14 * math.sqrt(max(ea, 0.0))) * (1.35 * razao - 0.35))
    rn = rns - rnl
    eto = (0.408 * delta * rn + gama * 900 / (t + 273) * u2 * (es - ea)) / (delta + gama * (1 + 0.34 * u2))
    return max(eto, 0.0)


# ------------------------------------------------------------------ NASA POWER
def url_nasa(lat: float, lon: float, inicio: date, fim: date) -> str:
    return (f"{NASA_URL}?parameters={','.join(PARAMETROS_NASA)}&community=AG&longitude={lon:.4f}"
            f"&latitude={lat:.4f}&start={inicio:%Y%m%d}&end={fim:%Y%m%d}&format=JSON")


def ler_json_nasa(dados: dict, lat: float, altitude: float | None = None) -> dict[date, float]:
    """Calcula a ETo diária a partir do JSON da NASA POWER. Altitude: a informada ou a da grade da NASA.
    Radiação em kWh/m²/dia é convertida para MJ/m²/dia (× 3,6)."""
    try:
        par = dados["properties"]["parameter"]
    except (KeyError, TypeError):
        raise ValueError("Resposta da NASA POWER sem o bloco de parâmetros.")
    falta = [k for k in PARAMETROS_NASA if k not in par]
    if falta:
        raise ValueError(f"Resposta da NASA POWER sem {', '.join(falta)}.")
    if altitude is None:
        try:
            altitude = float(dados["geometry"]["coordinates"][2])
        except (KeyError, IndexError, TypeError, ValueError):
            raise ValueError("Sem altitude: informe a altitude do talhão.")
    un = str(dados.get("parameters", {}).get("ALLSKY_SFC_SW_DWN", {}).get("units", "")).lower()
    fator_rs = 3.6 if "kw" in un else 1.0
    out = {}
    for k in par["T2M_MAX"]:
        try:
            v = {p: float(par[p][k]) for p in PARAMETROS_NASA}
        except (KeyError, TypeError, ValueError):
            continue
        if any(x <= -900 for x in v.values()):  # -999 = falha
            continue
        d = date(int(k[:4]), int(k[4:6]), int(k[6:8]))
        out[d] = eto_pm(v["T2M_MAX"], v["T2M_MIN"], v["ALLSKY_SFC_SW_DWN"] * fator_rs, v["WS2M"],
                        lat, altitude, d, ur_media=v["RH2M"])
    return out


def baixar_nasa(lat: float, lon: float, inicio: date, fim: date, altitude: float | None = None,
                timeout: int = 90) -> dict[date, float]:
    r = requests.get(url_nasa(lat, lon, max(inicio, date(PRIMEIRO_ANO_NASA, 1, 1)), fim), timeout=timeout)
    r.raise_for_status()
    return ler_json_nasa(r.json(), lat, altitude)


# ------------------------------------------------------------------ CSV de ETo
def ler_csv_eto(texto: str) -> dict[date, float]:
    """CSV com uma coluna de data e uma de ETo (mm/dia): BR-DWGD/DataClimaBR, INMET ou estação própria.
    Aceita ; ou , como separador, data AAAA-MM-DD ou DD/MM/AAAA, e vírgula decimal."""
    linhas = [l for l in texto.replace("\r", "").split("\n") if l.strip()]
    i = next((j for j, l in enumerate(linhas) if re.search(r"ETO|ET0|EVAPO", l.upper())), None)
    if i is None:
        return {}
    sep = ";" if ";" in linhas[i] else ","
    leitor = csv.reader(io.StringIO("\n".join(linhas[i:])), delimiter=sep)
    cab = [h.strip().upper() for h in next(leitor)]
    ieto = next(j for j, h in enumerate(cab) if re.search(r"ETO|ET0|EVAPO", h))
    idata = next((j for j, h in enumerate(cab) if re.search(r"DATA|DATE", h)), 0)
    out: dict[date, float] = {}
    for c in leitor:
        c = [x.strip().strip('"') for x in c]
        try:
            s = c[idata]
            m = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
            if m:
                d = date(int(m[1]), int(m[2]), int(m[3]))
            else:
                m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
                if not m:
                    continue
                d = date(int(m[3]), int(m[2]), int(m[1]))
            v = float(c[ieto].replace(",", "."))
        except (ValueError, IndexError):
            continue
        if 0 <= v < 30:  # descarta falhas (-999) e valores impossíveis
            out[d] = v
    return out


# ------------------------------------------------------------------ demanda no ciclo
@dataclass
class DiaCiclo:
    dae: int
    kc: float
    eto: float   # média dos anos
    etc: float   # média dos anos


@dataclass
class Demanda:
    anos: list[int]
    totais: list[float]          # ETc do ciclo em cada ano (mm)
    media: float
    ano_exigente: float          # percentil 80: 1 em cada 5 anos a demanda passa disso
    anos_descartados: int
    diaria: list[DiaCiclo]
    por_periodo: list[tuple[str, float, float, float]] = field(default_factory=list)  # nome, DAE ini, DAE fim, mm


def periodo_download(plantio: date, fen: Fenologia, anos: int, p: Premissas | None = None,
                     hoje: date | None = None) -> tuple[date, date]:
    p = p or Premissas()
    hoje = hoje or date.today()
    dur = p.dias_semeadura_emergencia + math.ceil(fen.maturidade)
    ini = date(max(PRIMEIRO_ANO_NASA, plantio.year - anos), 1, 1)
    fim = _mesmo_dia(plantio, plantio.year - 1) + timedelta(days=dur)
    return ini, min(fim, hoje - timedelta(days=10))


def demanda(serie_eto: dict[date, float], plantio: date, fen: Fenologia,
            p: Premissas | None = None) -> Demanda:
    """ETc diária e total do ciclo, ano a ano, para a data de semeadura repetida em cada ano da série.
    Até MAX_FALHAS_POR_ANO dias sem ETo são preenchidos com a média da janela daquele ano."""
    p = p or Premissas()
    if not serie_eto:
        raise ValueError("Série de ETo vazia.")
    n = math.ceil(fen.maturidade)
    kcs = [kc(d + 0.5, fen, p) for d in range(n)]  # Kc no meio de cada dia
    a0, a1 = min(serie_eto).year, max(serie_eto).year
    anos, totais, desc = [], [], 0
    soma_eto, soma_etc = [0.0] * n, [0.0] * n
    for ano in range(a0, a1 + 1):
        emerg = _mesmo_dia(plantio, ano) + timedelta(days=p.dias_semeadura_emergencia)
        dias = [emerg + timedelta(days=k) for k in range(n)]
        vals = [serie_eto.get(d) for d in dias]
        falhas = sum(v is None for v in vals)
        if falhas > MAX_FALHAS_POR_ANO:
            if dias[0] >= min(serie_eto) and dias[-1] <= max(serie_eto):
                desc += 1
            continue
        m = mean(v for v in vals if v is not None)
        vals = [m if v is None else v for v in vals]
        anos.append(ano)
        totais.append(sum(k * v for k, v in zip(kcs, vals)))
        for i, v in enumerate(vals):
            soma_eto[i] += v
            soma_etc[i] += kcs[i] * v
    if len(totais) < 3:
        raise ValueError(f"Só {len(totais)} ano(s) com a janela completa de ETo. Use um período maior.")
    na = len(anos)
    diaria = [DiaCiclo(i, kcs[i], soma_eto[i] / na, soma_etc[i] / na) for i in range(n)]
    por_periodo = []
    for nome, d0, d1 in fen.periodos():
        mm = sum(x.etc for x in diaria if d0 <= x.dae + 0.5 < d1)
        por_periodo.append((nome, d0, d1, mm))
    return Demanda(anos, totais, mean(totais), _quantil(totais, 0.8), desc, diaria, por_periodo)
