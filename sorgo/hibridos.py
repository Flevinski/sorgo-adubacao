"""Catálogo de híbridos de sorgo granífero, lido de data/hibridos.xlsx.

Aba "hibridos", uma linha por material. Colunas obrigatórias: hibrido, ciclo_dias.
Opcionais: empresa, fonte, e coeficientes por tonelada de grão (kg/t):
exp_N, exp_P2O5, exp_K2O, exp_S (exportação nos grãos) e ext_N, ext_P2O5, ext_K2O (extração total).
Coeficiente em branco = usa o padrão da Embrapa (Coelho, 2023).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

ARQUIVO = Path(__file__).resolve().parent.parent / "data" / "hibridos.xlsx"
ABA = "hibridos"
OBRIGATORIAS = ["hibrido", "ciclo_dias"]
COEF_EXP = {"exp_N": "N", "exp_P2O5": "P2O5", "exp_K2O": "K2O", "exp_S": "S"}
COEF_EXT = {"ext_N": "N", "ext_P2O5": "P2O5", "ext_K2O": "K2O"}
COLUNAS = ["hibrido", "empresa", "ciclo_dias", *COEF_EXP, *COEF_EXT, "fonte"]


@dataclass
class Hibrido:
    nome: str
    ciclo_dias: int
    empresa: str = ""
    fonte: str = ""
    exportacao: dict[str, float] = field(default_factory=dict)  # só os informados
    extracao: dict[str, float] = field(default_factory=dict)

    @property
    def rotulo(self) -> str:
        return f"{self.nome} ({self.empresa})" if self.empresa else self.nome


def _num(v) -> float | None:
    if v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and not v.strip()):
        return None
    return float(str(v).replace(",", "."))


def carregar(arquivo: Path | str = ARQUIVO) -> tuple[list[Hibrido], list[str]]:
    """Retorna (híbridos válidos, avisos). Sem arquivo ou sem linhas: lista vazia."""
    arquivo = Path(arquivo)
    if not arquivo.exists():
        return [], []
    df = pd.read_excel(arquivo, sheet_name=ABA, dtype=object)
    df.columns = [str(c).strip() for c in df.columns]
    faltam = [c for c in OBRIGATORIAS if c not in df.columns]
    if faltam:
        return [], [f"Planilha de híbridos sem a(s) coluna(s): {', '.join(faltam)}."]
    out, avisos, vistos = [], [], set()
    for i, r in df.iterrows():
        linha = i + 2  # linha no Excel (cabeçalho = 1)
        nome = str(r.get("hibrido") or "").strip()
        if not nome or nome.lower() == "nan":
            continue
        try:
            ciclo = _num(r.get("ciclo_dias"))
        except ValueError:
            ciclo = None
        if not ciclo or ciclo <= 0:
            avisos.append(f"Linha {linha} ({nome}): ciclo_dias vazio ou inválido; híbrido ignorado.")
            continue
        if nome.lower() in vistos:
            avisos.append(f"Linha {linha}: {nome} repetido; vale a primeira ocorrência.")
            continue
        vistos.add(nome.lower())
        exp, ext = {}, {}
        for col, nut in [*COEF_EXP.items(), *COEF_EXT.items()]:
            if col not in df.columns:
                continue
            try:
                v = _num(r.get(col))
            except ValueError:
                avisos.append(f"Linha {linha} ({nome}): {col} não é número; usei o padrão.")
                continue
            if v is not None:
                (exp if col in COEF_EXP else ext)[nut] = v
        txt = lambda c: "" if pd.isna(r.get(c)) else str(r.get(c) or "").strip()
        out.append(Hibrido(nome, int(round(ciclo)), txt("empresa"), txt("fonte"), exp, ext))
    return out, avisos
