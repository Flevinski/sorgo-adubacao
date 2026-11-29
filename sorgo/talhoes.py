"""Talhões da fazenda: tabela editável no app -> lista validada de Talhao."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import pandas as pd

from sorgo.hibridos import Hibrido

KG_SACA = 60

EPOCAS = {"safrinha": "2ª safra (safrinha)", "safra": "Safra de verão"}
ANTECESSORAS = {"soja": "Soja", "milho": "Milho", "feijao": "Feijão", "algodao": "Algodão",
                "pasto": "Pastagem / braquiária", "pousio": "Pousio", "outra": "Outra"}
SISTEMAS = {"auto": "Automático pelo estado", "cerrado": "Cerrado (Embrapa)", "mg": "Minas Gerais (CFSEMG)"}

# Colunas da tabela, na ordem em que aparecem no app.
C_NOME, C_AREA, C_EPOCA, C_ANT = "Talhão", "Área plantada (ha)", "Época", "Cultura antecessora"
C_DATA, C_PROD, C_SIS, C_HIB, C_CICLO = ("Data de plantio estimada", "Produtividade esperada (sc/ha)",
                                         "Sistema de interpretação", "Híbrido", "Ciclo (dias)")
COLUNAS = [C_NOME, C_AREA, C_EPOCA, C_ANT, C_DATA, C_PROD, C_SIS, C_HIB, C_CICLO]


@dataclass
class Talhao:
    nome: str
    area_ha: float
    epoca: str          # chave de EPOCAS
    antecessora: str    # chave de ANTECESSORAS
    plantio: date
    prod_sc: float
    sistema: str        # chave de SISTEMAS
    hibrido: str
    ciclo: int
    hibrido_cadastrado: Hibrido | None = None

    @property
    def prod_t(self) -> float:
        return self.prod_sc * KG_SACA / 1000

    @property
    def chave(self) -> str:
        """Identificador estável para os campos do talhão no app."""
        return re.sub(r"\W+", "_", self.nome.strip().lower())


def exemplo(plantio: date) -> pd.DataFrame:
    return pd.DataFrame([{C_NOME: "Talhão 1", C_AREA: 100.0, C_EPOCA: EPOCAS["safrinha"], C_ANT: ANTECESSORAS["soja"],
                          C_DATA: plantio, C_PROD: 83.0, C_SIS: SISTEMAS["auto"], C_HIB: "", C_CICLO: 115}],
                        columns=COLUNAS)


def _chave_por_rotulo(d: dict, rotulo) -> str | None:
    return next((k for k, v in d.items() if v == rotulo), None)


def _vazio(v) -> bool:
    return v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and not v.strip()) \
        or (not isinstance(v, str) and pd.isna(v))


def validar(df: pd.DataFrame, catalogo: list[Hibrido]) -> tuple[list[Talhao], list[str]]:
    """Retorna (talhões válidos, erros por linha). Linhas totalmente vazias são ignoradas."""
    por_nome = {h.nome.lower(): h for h in catalogo}
    ok, erros, vistos = [], [], set()
    for i, r in df.reset_index(drop=True).iterrows():
        if all(_vazio(r.get(c)) for c in COLUNAS):
            continue
        n = i + 1
        nome = "" if _vazio(r.get(C_NOME)) else str(r[C_NOME]).strip()
        rot = nome or f"linha {n}"
        prob = []
        if not nome:
            prob.append("sem nome")
        elif nome.lower() in vistos:
            prob.append("nome repetido")
        if nome:
            vistos.add(nome.lower())
        area = r.get(C_AREA)
        if _vazio(area) or float(area) <= 0:
            prob.append("área deve ser maior que zero")
        epoca = _chave_por_rotulo(EPOCAS, r.get(C_EPOCA))
        if not epoca:
            prob.append("escolha a época")
        ant = _chave_por_rotulo(ANTECESSORAS, r.get(C_ANT))
        if not ant:
            prob.append("escolha a cultura antecessora")
        data = r.get(C_DATA)
        if _vazio(data):
            prob.append("informe a data de plantio")
        else:
            data = pd.Timestamp(data).date()
        prod = r.get(C_PROD)
        if _vazio(prod) or not 10 <= float(prod) <= 250:
            prob.append("produtividade entre 10 e 250 sc/ha")
        sis = _chave_por_rotulo(SISTEMAS, r.get(C_SIS)) or "auto"
        hib_nome = "" if _vazio(r.get(C_HIB)) else str(r[C_HIB]).strip()
        hib = por_nome.get(hib_nome.lower())
        if hib:
            ciclo = hib.ciclo_dias
        else:
            c = r.get(C_CICLO)
            ciclo = None if _vazio(c) else int(round(float(c)))
            if ciclo is None or not 60 <= ciclo <= 200:
                prob.append("híbrido fora do catálogo: informe o ciclo (60 a 200 dias)")
        if prob:
            erros.append(f"{rot}: {'; '.join(prob)}.")
            continue
        ok.append(Talhao(nome, float(area), epoca, ant, data, float(prod), sis, hib.nome if hib else hib_nome,
                         ciclo, hib))
    return ok, erros
