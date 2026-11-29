"""Chuva diária de estações pluviométricas da ANA (HidroWeb / Rede Hidrometeorológica Nacional).

Usa o serviço público da ANA (sem cadastro):
- HidroInventario: lista as estações pluviométricas de um estado, com coordenadas e período.
- HidroSerieHistorica: série de chuva da estação, um registro por mês com Chuva01..Chuva31.

Quando o mesmo mês existe como dado bruto (nível 1) e consistido (nível 2), vale o consistido.
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = "https://telemetriaws1.ana.gov.br/ServiceANA.asmx"

# Nome do estado como a ANA grava (a busca da ANA é por trecho do nome, por isso
# o resultado é filtrado depois pelo nome exato: "MATO GROSSO" também traz MS).
NOME_ESTADO = {
    "AC": "ACRE", "AL": "ALAGOAS", "AM": "AMAZONAS", "AP": "AMAPÁ", "BA": "BAHIA", "CE": "CEARÁ",
    "DF": "DISTRITO FEDERAL", "ES": "ESPÍRITO SANTO", "GO": "GOIÁS", "MA": "MARANHÃO",
    "MG": "MINAS GERAIS", "MS": "MATO GROSSO DO SUL", "MT": "MATO GROSSO", "PA": "PARÁ",
    "PB": "PARAÍBA", "PE": "PERNAMBUCO", "PI": "PIAUÍ", "PR": "PARANÁ", "RJ": "RIO DE JANEIRO",
    "RN": "RIO GRANDE DO NORTE", "RO": "RONDÔNIA", "RR": "RORAIMA", "RS": "RIO GRANDE DO SUL",
    "SC": "SANTA CATARINA", "SE": "SERGIPE", "SP": "SÃO PAULO", "TO": "TOCANTINS",
}

VIZINHOS = {
    "AC": ["AM", "RO"], "AL": ["PE", "SE", "BA"], "AM": ["AC", "RO", "MT", "PA", "RR"],
    "AP": ["PA"], "BA": ["SE", "AL", "PE", "PI", "TO", "GO", "MG", "ES"],
    "CE": ["PI", "PE", "PB", "RN"], "DF": ["GO", "MG"], "ES": ["BA", "MG", "RJ"],
    "GO": ["DF", "MG", "BA", "TO", "MT", "MS"], "MA": ["PA", "TO", "PI"],
    "MG": ["SP", "RJ", "ES", "BA", "GO", "DF", "MS"], "MS": ["MT", "GO", "MG", "SP", "PR"],
    "MT": ["RO", "AM", "PA", "TO", "GO", "MS"], "PA": ["AP", "AM", "RR", "MT", "TO", "MA"],
    "PB": ["RN", "CE", "PE"], "PE": ["PB", "CE", "PI", "BA", "AL"], "PI": ["MA", "TO", "BA", "PE", "CE"],
    "PR": ["SP", "MS", "SC"], "RJ": ["ES", "MG", "SP"], "RN": ["CE", "PB"], "RO": ["AC", "AM", "MT"],
    "RR": ["AM", "PA"], "RS": ["SC"], "SC": ["PR", "RS"], "SE": ["AL", "BA"],
    "SP": ["MG", "RJ", "PR", "MS"], "TO": ["MA", "PI", "BA", "GO", "MT", "PA"],
}


def _sessao() -> requests.Session:
    """Sessão com novas tentativas: o serviço da ANA às vezes recusa uma chamada e aceita a seguinte."""
    s = requests.Session()
    tent = Retry(total=3, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504),
                 allowed_methods=("GET",), raise_on_status=False)
    s.mount("https://", HTTPAdapter(max_retries=tent))
    s.headers["User-Agent"] = "sorgo-adubacao (github.com/Flevinski/sorgo-adubacao)"
    return s


@dataclass
class Estacao:
    codigo: str
    nome: str
    uf: str
    lat: float
    lon: float
    responsavel: str
    inicio: int | None
    fim: int | None  # None = sem data de fim (pode estar ativa)
    distancia_km: float = 0.0

    @property
    def periodo(self) -> str:
        return f"{self.inicio or '?'}–{self.fim or 'hoje'}"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _filhos(el) -> dict[str, str]:
    return {_local(c.tag): (c.text or "").strip() for c in el}


def _ano(txt: str) -> int | None:
    return int(txt[:4]) if txt[:4].isdigit() else None


def ler_inventario(xml: str | bytes, uf: str) -> list[Estacao]:
    raiz = ET.fromstring(xml)
    nome_uf = NOME_ESTADO[uf]
    out = []
    for el in raiz.iter():
        if _local(el.tag) != "Table":
            continue
        d = _filhos(el)
        if d.get("nmEstado", "").upper() != nome_uf or not d.get("PeriodoPluviometroInicio"):
            continue
        try:
            lat, lon = float(d["Latitude"]), float(d["Longitude"])
        except (KeyError, ValueError):
            continue
        out.append(Estacao(d.get("Codigo", ""), d.get("Nome", ""), uf, lat, lon, d.get("ResponsavelSigla", ""),
                           _ano(d.get("PeriodoPluviometroInicio", "")), _ano(d.get("PeriodoPluviometroFim", ""))))
    return out


def baixar_inventario(uf: str, timeout: int = 60) -> list[Estacao]:
    params = {"codEstDE": "", "codEstATE": "", "tpEst": "2", "nmEst": "", "nmRio": "", "codSubBacia": "",
              "codBacia": "", "nmMunicipio": "", "nmEstado": NOME_ESTADO[uf], "sgResp": "", "sgOper": "",
              "telemetrica": ""}
    r = _sessao().get(f"{BASE}/HidroInventario", params=params, timeout=timeout)
    r.raise_for_status()
    return ler_inventario(r.content, uf)


def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def candidatas(estacoes: list[Estacao], lat: float, lon: float, ano_plantio: int, anos: int,
               raio_km: float = 60) -> list[Estacao]:
    """Estações no raio, com período que cobre ao menos parte do histórico pedido, da mais próxima à mais distante."""
    ini_desejado = ano_plantio - anos
    vistos, out = set(), []
    for e in estacoes:
        if e.codigo in vistos:
            continue
        vistos.add(e.codigo)
        e.distancia_km = distancia_km(lat, lon, e.lat, e.lon)
        if e.distancia_km > raio_km:
            continue
        if e.fim is not None and e.fim < ini_desejado + 5:
            continue  # parou antes de juntar 5 anos dentro do período pedido
        out.append(e)
    return sorted(out, key=lambda e: e.distancia_km)


def ler_serie(xml: str | bytes) -> dict[date, float]:
    raiz = ET.fromstring(xml)
    meses: dict[tuple[int, int], tuple[int, dict]] = {}
    for el in raiz.iter():
        if _local(el.tag) != "SerieHistorica":
            continue
        d = _filhos(el)
        dh = d.get("DataHora", "")
        if len(dh) < 7 or not dh[:4].isdigit():
            continue
        chave = (int(dh[:4]), int(dh[5:7]))
        nivel = int(d.get("NivelConsistencia") or 0)
        if chave not in meses or nivel > meses[chave][0]:
            meses[chave] = (nivel, d)
    out: dict[date, float] = {}
    for (ano, mes), (_, d) in meses.items():
        for dia in range(1, 32):
            txt = d.get(f"Chuva{dia:02d}", "")
            if txt == "":
                continue  # falha
            try:
                v = float(txt.replace(",", "."))
                dt = date(ano, mes, dia)
            except ValueError:
                continue
            if v >= 0:
                out[dt] = v
    return out


def baixar_serie(codigo: str, inicio: date, fim: date, timeout: int = 90) -> dict[date, float]:
    params = {"codEstacao": codigo, "dataInicio": f"{inicio:%d/%m/%Y}", "dataFim": f"{fim:%d/%m/%Y}",
              "tipoDados": "2", "nivelConsistencia": ""}
    r = _sessao().get(f"{BASE}/HidroSerieHistorica", params=params, timeout=timeout)
    r.raise_for_status()
    return ler_serie(r.content)
