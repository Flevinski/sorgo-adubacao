"""Dose de micronutrientes (B, Cu, Mn, Zn) do sorgo.

Critério escolhido pelo usuário: para cada nutriente, vale a MAIOR entre
  (a) a dose pela análise de solo (Embrapa Cerrados, Documentos 80, Resende 2003) e
  (b) a extração do híbrido (catálogo, g/t) × produtividade esperada.
Ferro: sem dose. O Doc. 80 não recomenda Fe no solo (exigiria 50–100 kg/ha) e os
valores de extração de Fe do catálogo parecem incluir contaminação por terra.
"""
from __future__ import annotations

from dataclasses import dataclass

MICROS_DOSE = ["B", "Cu", "Mn", "Zn"]
NOMES = {"B": "Boro", "Cu": "Cobre", "Fe": "Ferro", "Mn": "Manganês", "Zn": "Zinco"}

# Faixas consideradas adequadas no solo, mg/dm³ (Embrapa Cerrados Doc. 80, Tabela 1).
# B em água quente; Cu, Mn e Zn em Mehlich-1.
FAIXA_ADEQUADA = {
    "cerrado": {"B": (0.3, 0.5), "Cu": (0.5, 0.8), "Mn": (2.0, 5.0), "Zn": (1.1, 1.6)},   # Galrão (1999)
    "mg": {"B": (0.36, 0.60), "Cu": (0.8, 1.2), "Mn": (6.0, 8.0), "Zn": (1.0, 1.5)},     # Alvarez V. et al. (1999)
}
FONTE_FAIXA = {"cerrado": "Galrão (1999)", "mg": "Alvarez V. et al. (1999), 5ª Aproximação"}

# Dose corretiva a lanço, kg/ha (Sousa, 1998, em Doc. 80): Zn 4–6, B 0,5–2, Cu 1–4, Mn 3–6.
DOSE_CORRETIVA_FAIXA = {"B": (0.5, 2.0), "Cu": (1.0, 4.0), "Mn": (3.0, 6.0), "Zn": (4.0, 6.0)}
# PREMISSA: ponto médio da faixa.
DOSE_CORRETIVA = {k: (a + b) / 2 for k, (a, b) in DOSE_CORRETIVA_FAIXA.items()}
# Doc. 80: teor médio → 1/4 da dose corretiva; alto → dispensa.
# PREMISSA: abaixo da faixa adequada = baixo (dose corretiva inteira); dentro = médio; acima = alto.


@dataclass
class DoseMicro:
    nutriente: str
    teor: float | None
    classe: str  # baixo | médio | alto | sem análise
    dose_solo: float | None  # kg/ha pela análise; None = sem análise
    extracao: float | None  # kg/ha extraídos pelo híbrido; None = sem coeficiente
    exportacao: float | None
    dose: float  # kg/ha recomendados
    criterio: str


def classe(teor: float, faixa: tuple[float, float]) -> str:
    lo, hi = faixa
    if teor < lo:
        return "baixo"
    return "médio" if teor <= hi else "alto"


def dose_solo(nutriente: str, cls: str) -> float:
    return {"baixo": 1.0, "médio": 0.25, "alto": 0.0}[cls] * DOSE_CORRETIVA[nutriente]


def recomendar(teores: dict[str, float | None], sistema: str, prod_t_ha: float,
               extracao_g_t: dict[str, float], exportacao_g_t: dict[str, float]) -> dict[str, DoseMicro]:
    sis = "cerrado" if sistema == "cerrado" else "mg"
    out: dict[str, DoseMicro] = {}
    for n in MICROS_DOSE:
        teor = teores.get(n)
        if teor is None:
            cls, ds = "sem análise", None
        else:
            cls = classe(teor, FAIXA_ADEQUADA[sis][n])
            ds = dose_solo(n, cls)
        ext = extracao_g_t.get(n)
        ext_kg = ext * prod_t_ha / 1000 if ext is not None else None
        exp = exportacao_g_t.get(n)
        exp_kg = exp * prod_t_ha / 1000 if exp is not None else None
        candidatos = [(v, c) for v, c in ((ds, "análise de solo"), (ext_kg, "extração do híbrido")) if v is not None]
        if candidatos:
            dose, crit = max(candidatos, key=lambda t: t[0])
            if dose == 0:
                crit = "teor alto e híbrido sem extração informada" if ext_kg is None else crit
        else:
            dose, crit = 0.0, "sem análise e sem coeficiente do híbrido"
        out[n] = DoseMicro(n, teor, cls, ds, ext_kg, exp_kg, dose, crit)
    return out
