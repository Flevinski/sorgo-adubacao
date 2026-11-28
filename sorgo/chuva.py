"""Chuva histórica na janela do ciclo do sorgo.

Fonte automática: NASA POWER, parâmetro PRECTOTCORR (precipitação diária
corrigida, mm/dia), API pública sem chave, dados desde 1981.
Também lê CSV de estação (INMET) ou de pluviômetro próprio.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import mean, median

import requests

NASA_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
PRIMEIRO_ANO_NASA = 1981
MAX_FALHAS_POR_ANO = 3


def url_nasa(lat: float, lon: float, inicio: date, fim: date, formato: str = "JSON") -> str:
    return (f"{NASA_URL}?parameters=PRECTOTCORR&community=AG&longitude={lon:.4f}&latitude={lat:.4f}"
            f"&start={inicio:%Y%m%d}&end={fim:%Y%m%d}&format={formato}")


def periodo_download(plantio: date, ciclo_dias: int, anos: int, hoje: date | None = None) -> tuple[date, date]:
    """Do 1º de janeiro do ano mais antigo até o fim da janela do último ano completo."""
    hoje = hoje or date.today()
    ini = date(max(PRIMEIRO_ANO_NASA, plantio.year - anos), 1, 1)
    fim = _mesmo_dia(plantio, plantio.year - 1) + timedelta(days=ciclo_dias)
    limite = hoje - timedelta(days=10)  # dado "near real time" chega com atraso
    return ini, min(fim, limite)


def _mesmo_dia(d: date, ano: int) -> date:
    try:
        return d.replace(year=ano)
    except ValueError:  # 29/02 em ano não bissexto
        return date(ano, 2, 28)


def _achar_serie(obj) -> dict | None:
    """Procura no JSON o dicionário {AAAAMMDD: valor}, sem depender da estrutura exata."""
    if isinstance(obj, dict):
        if obj and all(isinstance(k, str) and re.fullmatch(r"\d{8}", k) for k in obj):
            return obj
        prioridade = sorted(obj, key=lambda k: k != "PRECTOTCORR")
        for k in prioridade:
            achou = _achar_serie(obj[k])
            if achou:
                return achou
    return None


def ler_json_nasa(dados: dict) -> dict[date, float]:
    serie = _achar_serie(dados)
    if not serie:
        raise ValueError("Resposta da NASA POWER sem série diária de PRECTOTCORR.")
    out = {}
    for k, v in serie.items():
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if v < 0:  # valor de preenchimento (-999) = falha
            continue
        out[date(int(k[:4]), int(k[4:6]), int(k[6:]))] = v
    return out


def baixar_nasa(lat: float, lon: float, inicio: date, fim: date, timeout: int = 90) -> dict[date, float]:
    r = requests.get(url_nasa(lat, lon, inicio, fim), timeout=timeout)
    r.raise_for_status()
    return ler_json_nasa(r.json())


def ler_csv(texto: str) -> dict[date, float]:
    """Lê CSV da NASA POWER, do INMET ou de pluviômetro (coluna de data + coluna de chuva)."""
    linhas = texto.replace("\r", "").split("\n")
    i = next((j + 1 for j, l in enumerate(linhas) if "-END HEADER-" in l), 0)
    while i < len(linhas) and not re.search(r"[A-Za-z]", linhas[i]):
        i += 1
    if i >= len(linhas):
        return {}
    sep = ";" if ";" in linhas[i] else ","
    leitor = csv.reader(io.StringIO("\n".join(linhas[i:])), delimiter=sep)
    cab = [h.strip().upper() for h in next(leitor)]

    def idx(*nomes):
        return next((cab.index(n) for n in nomes if n in cab), -1)

    iy, im, idy, idoy = idx("YEAR"), idx("MO"), idx("DY"), idx("DOY")
    ichuva = next((j for j, h in enumerate(cab) if re.search(r"PRECTOT|PRECIP|CHUVA|RAIN|PRCP", h)), -1)
    idata = next((j for j, h in enumerate(cab) if re.search(r"DATA|DATE", h)), 0)
    out: dict[date, float] = {}
    for c in leitor:
        c = [x.strip().strip('"') for x in c]
        if len(c) < 2:
            continue
        try:
            if iy >= 0 and im >= 0 and idy >= 0:
                d = date(int(c[iy]), int(c[im]), int(c[idy]))
            elif iy >= 0 and idoy >= 0:
                d = date(int(c[iy]), 1, 1) + timedelta(days=int(c[idoy]) - 1)
            else:
                s = c[idata]
                m = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
                if m:
                    d = date(int(m[1]), int(m[2]), int(m[3]))
                else:
                    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
                    if not m:
                        continue
                    d = date(int(m[3]), int(m[2]), int(m[1]))
            v = float(c[ichuva if ichuva >= 0 else -1].replace(",", "."))
        except (ValueError, IndexError):
            continue
        if v >= 0:
            out[d] = v
    return out


@dataclass
class EstatisticaChuva:
    anos: list[int]
    totais: list[float]
    media: float
    mediana: float
    ano_seco: float  # percentil 20: 1 em cada 5 anos fica abaixo
    anos_descartados: int
    mensal: dict[int, float]  # mês -> média de chuva (mm) dos dias do mês dentro da janela

    def anos_abaixo(self, limite: float) -> int:
        return sum(t < limite for t in self.totais)


def _quantil(valores: list[float], q: float) -> float:
    s = sorted(valores)
    p = (len(s) - 1) * q
    lo = int(p)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (p - lo)


def estatisticas(serie: dict[date, float], plantio: date, ciclo_dias: int) -> EstatisticaChuva:
    if not serie:
        raise ValueError("Série de chuva vazia.")
    a0, a1 = min(serie).year, max(serie).year
    anos, totais, desc = [], [], 0
    soma_mes: dict[int, float] = {}
    for ano in range(a0, a1 + 1):
        ini = _mesmo_dia(plantio, ano)
        dias = [ini + timedelta(days=k) for k in range(ciclo_dias)]
        falhas = sum(d not in serie for d in dias)
        if falhas > MAX_FALHAS_POR_ANO:
            if dias[-1] <= max(serie) and dias[0] >= min(serie):
                desc += 1
            continue
        anos.append(ano)
        totais.append(sum(serie.get(d, 0.0) for d in dias))
        for d in dias:
            soma_mes[d.month] = soma_mes.get(d.month, 0.0) + serie.get(d, 0.0)
    if len(totais) < 3:
        raise ValueError(f"Só {len(totais)} ano(s) com a janela completa. Use um período maior.")
    ordem_meses = []
    for k in range(ciclo_dias):
        m = (plantio + timedelta(days=k)).month
        if m not in ordem_meses:
            ordem_meses.append(m)
    mensal = {m: soma_mes.get(m, 0.0) / len(totais) for m in ordem_meses}
    return EstatisticaChuva(anos, totais, mean(totais), median(totais), _quantil(totais, 0.2), desc, mensal)
