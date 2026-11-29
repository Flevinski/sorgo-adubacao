"""Histórico de culturas por talhão (cultura antecessora e adubação aplicada)."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

KG_SACA = 60
UNIDADES = {"sc": "sc/ha (60 kg)", "t": "t/ha", "kg": "kg/ha"}
CULTURAS = {"soja": "Soja", "milho": "Milho", "feijao": "Feijão", "algodao": "Algodão",
            "pasto": "Pastagem / braquiária", "pousio": "Pousio", "outra": "Outra"}


@dataclass
class Registro:
    id: int
    talhao_id: int
    safra: str            # ex.: 2025/26 ou 2026
    cultura: str          # chave de CULTURAS
    prod: float = 0.0     # na unidade abaixo
    unidade: str = "sc"
    n: float = 0.0        # kg/ha aplicados
    p2o5: float = 0.0
    k2o: float = 0.0
    s: float = 0.0

    @property
    def prod_t(self) -> float:
        return {"sc": self.prod * KG_SACA / 1000, "t": self.prod, "kg": self.prod / 1000}[self.unidade]

    def como_dict(self) -> dict:
        return asdict(self)


def chave_safra(safra: str) -> tuple[int, int]:
    """2025/26 -> (2025, 2026); 2026 -> (2026, 2026). Usada para ordenar."""
    m = re.fullmatch(r"\s*(\d{4})\s*(?:[/-]\s*(\d{2}|\d{4}))?\s*", safra or "")
    if not m:
        return (0, 0)
    a = int(m.group(1))
    b = m.group(2)
    if b is None:
        return (a, a)
    b = int(b) if len(b) == 4 else (a // 100) * 100 + int(b)
    return (a, b)


def problemas(r: Registro) -> list[str]:
    out = []
    a, b = chave_safra(r.safra)
    if not a:
        out.append("safra no formato 2025/26 ou 2026")
    elif b not in (a, a + 1):
        out.append("safra: o segundo ano deve ser o seguinte ao primeiro (ex.: 2025/26)")
    if r.cultura not in CULTURAS:
        out.append("escolha a cultura")
    if r.unidade not in UNIDADES:
        out.append("escolha a unidade da produtividade")
    for nome, v, hi in (("produtividade", r.prod, 20000), ("N", r.n, 500), ("P₂O₅", r.p2o5, 500),
                        ("K₂O", r.k2o, 500), ("S", r.s, 300)):
        if v is None or v < 0 or v > hi:
            out.append(f"{nome} entre 0 e {hi}")
    return out


def do_talhao(registros: list[Registro], talhao_id: int) -> list[Registro]:
    """Registros do talhão, do mais recente para o mais antigo."""
    return sorted((r for r in registros if r.talhao_id == talhao_id),
                  key=lambda r: (chave_safra(r.safra), r.id), reverse=True)


def mais_recente(registros: list[Registro], talhao_id: int) -> Registro | None:
    lst = do_talhao(registros, talhao_id)
    return lst[0] if lst else None
