"""Lista de fertilizantes e cálculo das doses para fechar a recomendação.

O usuário escolhe os produtos e em que momento entram; o app calcula a dose
de cada um (kg/ha) que mais aproxima o total recomendado de cada nutriente
(mínimos quadrados não negativos sobre o desvio relativo) e avisa quando a
diferença passa da folga (±10%).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

NUTRIENTES = ["N", "P2O5", "K2O", "S", "B", "Cu", "Mn", "Zn"]
ROTULO = {"N": "N", "P2O5": "P₂O₅", "K2O": "K₂O", "S": "S", "B": "B", "Cu": "Cu", "Mn": "Mn", "Zn": "Zn"}
MOMENTOS = {"lanco": "A lanço, antes do plantio", "semeadura": "Semeadura (sulco)",
            "cobertura": "Cobertura (plantas com 30–40 cm)"}
FOLGA = 0.10

# Garantias típicas de mercado (% em peso). Conferir o rótulo do produto usado.
PADRAO: list[dict] = [
    {"nome": "Ureia", "N": 45},
    {"nome": "Sulfato de amônio", "N": 20, "S": 22},
    {"nome": "Nitrato de amônio", "N": 32},
    {"nome": "MAP", "N": 11, "P2O5": 52},
    {"nome": "Superfosfato triplo", "P2O5": 46},
    {"nome": "Superfosfato simples", "P2O5": 18, "S": 10},
    {"nome": "Cloreto de potássio", "K2O": 60},
    {"nome": "Sulfato de potássio", "K2O": 50, "S": 17},
    {"nome": "Formulado 08-28-16", "N": 8, "P2O5": 28, "K2O": 16},
    {"nome": "Gesso agrícola", "S": 15},
    {"nome": "Ácido bórico", "B": 17},
    {"nome": "Ulexita", "B": 10},
    {"nome": "Sulfato de cobre", "Cu": 24, "S": 12},
    {"nome": "Sulfato de manganês", "Mn": 31, "S": 18},
    {"nome": "Sulfato de zinco", "Zn": 35, "S": 17},
]


def lista_padrao() -> dict[int, dict]:
    return {i + 1: {"nome": p["nome"], **{n: float(p.get(n, 0)) for n in NUTRIENTES}} for i, p in enumerate(PADRAO)}


@dataclass
class Alvos:
    """Recomendação a fechar (kg/ha). N e K₂O separados entre plantio (lanço+semeadura) e cobertura."""
    n_plantio: float
    n_cobertura: float
    p2o5: float
    k2o_plantio: float
    k2o_cobertura: float
    s: float
    micros: dict[str, float] = field(default_factory=dict)

    def linhas(self) -> list[tuple[str, float]]:
        base = [("N no plantio", self.n_plantio), ("N em cobertura", self.n_cobertura), ("P₂O₅", self.p2o5),
                ("K₂O no plantio", self.k2o_plantio), ("K₂O em cobertura", self.k2o_cobertura), ("S", self.s)]
        return base + [(m, self.micros.get(m, 0.0)) for m in ("B", "Cu", "Mn", "Zn")]


@dataclass
class Fechamento:
    doses: list[tuple[str, str, float]]  # (momento, produto, kg/ha)
    balanco: list[dict]  # Item, Recomendado, Entregue, Diferença %, Situação
    alertas: list[str]


def _linha_matriz(prod: dict, momento: str) -> list[float]:
    g = {n: prod.get(n, 0.0) / 100 for n in NUTRIENTES}
    plantio = momento in ("lanco", "semeadura")
    return [g["N"] if plantio else 0.0, 0.0 if plantio else g["N"], g["P2O5"],
            g["K2O"] if plantio else 0.0, 0.0 if plantio else g["K2O"], g["S"],
            g["B"], g["Cu"], g["Mn"], g["Zn"]]


def nnls(a: np.ndarray, b: np.ndarray, max_iter: int = 500) -> np.ndarray:
    """Mínimos quadrados não negativos (Lawson–Hanson)."""
    m, n = a.shape
    x = np.zeros(n)
    passivo = np.zeros(n, dtype=bool)
    w = a.T @ (b - a @ x)
    tol = 1e-10 * max(1.0, float(np.abs(a).max(initial=0)))
    for _ in range(max_iter):
        if passivo.all() or (w[~passivo] <= tol).all():
            break
        j = int(np.argmax(np.where(passivo, -np.inf, w)))
        passivo[j] = True
        while True:
            z = np.zeros(n)
            z[passivo] = np.linalg.lstsq(a[:, passivo], b, rcond=None)[0]
            if (z[passivo] > tol).all():
                x = z
                break
            neg = passivo & (z <= tol)
            alfa = np.min(x[neg] / (x[neg] - z[neg]))
            x = x + alfa * (z - x)
            passivo &= x > tol
            x[~passivo] = 0.0
        w = a.T @ (b - a @ x)
    return x


def fechar(alvos: Alvos, escolha: list[tuple[str, dict]], folga: float = FOLGA) -> Fechamento:
    """escolha: lista de (momento, produto). Retorna doses e balanço."""
    itens = alvos.linhas()
    t = np.array([v for _, v in itens], dtype=float)
    al: list[str] = []
    if not escolha:
        return Fechamento([], [], ["Nenhum produto escolhido na aba 8."])
    a = np.array([_linha_matriz(p, m) for m, p in escolha], dtype=float).T  # itens × produtos
    usar = t > 1e-9
    peso = np.where(usar, 1 / np.where(usar, t, 1), 0.0)
    x = nnls(a[usar] * peso[usar, None], np.ones(int(usar.sum()))) if usar.any() else np.zeros(a.shape[1])
    entregue = a @ x
    doses = [(MOMENTOS[m], p["nome"], float(q)) for (m, p), q in zip(escolha, x)]
    bal = []
    for (rot, rec), ent in zip(itens, entregue):
        if rec <= 1e-9 and ent <= 1e-9:
            continue
        if rec > 1e-9:
            dif = (ent - rec) / rec
            sit = "ok" if abs(dif) <= folga + 1e-9 else ("falta" if dif < 0 else "sobra")
        else:
            dif, sit = None, "sem recomendação"
        bal.append({"Item": rot, "Recomendado (kg/ha)": rec, "Entregue (kg/ha)": float(ent),
                    "Diferença": None if dif is None else 100 * dif, "Situação": sit})
        if sit == "falta":
            al.append(f"{rot}: os produtos escolhidos entregam {ent:.2f} kg/ha, {100 * -dif:.0f}% abaixo do "
                      f"recomendado ({rec:.2f}). Inclua um produto com esse nutriente.")
        elif sit == "sobra":
            al.append(f"{rot}: entrega {ent:.2f} kg/ha, {100 * dif:.0f}% acima do recomendado ({rec:.2f}).")
    for (m, p), q in zip(escolha, x):
        if q < 1e-6:
            al.append(f"{p['nome']} ({MOMENTOS[m].lower()}): dose zero; o produto não ajuda a fechar a conta.")
    return Fechamento(doses, bal, al)
