"""Dose de micronutrientes (B, Cu, Mn, Zn) do sorgo.

Critério escolhido pelo usuário: dose = extração total pela planta × produtividade esperada.
Coeficiente do híbrido (catálogo, g/t); sem ele, a referência da Embrapa:
Coelho (2023), Embrapa Milho e Sorgo, Comunicado Técnico 258, Tabelas 2 e 5 — médias de
4 híbridos, produtividade média 6,53 t/ha, convertidas para g por t de grão.
Sem referência da Embrapa (caso do B), usa a média dos híbridos do catálogo que têm o coeficiente.
Ferro: sem dose (o Doc. 80 da Embrapa Cerrados não recomenda Fe no solo; a extração de Fe do
catálogo parece incluir contaminação por terra). A extração aparece só como informação.
A análise de solo é mostrada (classe pela Embrapa Cerrados, Doc. 80) mas não altera a dose.
"""
from __future__ import annotations

from dataclasses import dataclass

MICROS_DOSE = ["B", "Cu", "Mn", "Zn"]
NOMES = {"B": "Boro", "Cu": "Cobre", "Fe": "Ferro", "Mn": "Manganês", "Zn": "Zinco"}

PROD_CT258 = 6.53  # t/ha, média do ensaio
# Extração total (planta inteira), g/ha — CT 258, Tabela 2 (média)
EXTRACAO_CT258_G_HA = {"Cu": 66.68, "Fe": 2545.0, "Mn": 632.0, "Zn": 386.0}
# Exportação nos grãos, g/ha — CT 258, Tabela 5 (média)
EXPORTACAO_CT258_G_HA = {"Cu": 17.63, "Fe": 177.93, "Mn": 105.32, "Zn": 107.84}
EXTRACAO_EMBRAPA = {k: v / PROD_CT258 for k, v in EXTRACAO_CT258_G_HA.items()}  # g/t
EXPORTACAO_EMBRAPA = {k: v / PROD_CT258 for k, v in EXPORTACAO_CT258_G_HA.items()}  # g/t

# Faixas adequadas no solo, mg/dm³ (Embrapa Cerrados Doc. 80, Tabela 1) — só informação.
FAIXA_ADEQUADA = {
    "cerrado": {"B": (0.3, 0.5), "Cu": (0.5, 0.8), "Mn": (2.0, 5.0), "Zn": (1.1, 1.6)},   # Galrão (1999)
    "mg": {"B": (0.36, 0.60), "Cu": (0.8, 1.2), "Mn": (6.0, 8.0), "Zn": (1.0, 1.5)},     # Alvarez V. et al. (1999)
}


@dataclass
class DoseMicro:
    nutriente: str
    teor: float | None
    classe: str  # abaixo / dentro / acima da faixa adequada | sem análise
    coef_g_t: float | None  # extração usada, g/t
    origem: str  # "híbrido" | "Embrapa (CT 258)" | "sem referência"
    exportacao: float | None  # kg/ha, informação
    dose: float  # kg/ha


def classe(teor: float, faixa: tuple[float, float]) -> str:
    lo, hi = faixa
    if teor < lo:
        return "abaixo da faixa adequada"
    return "dentro da faixa adequada" if teor <= hi else "acima da faixa adequada"


def recomendar(teores: dict[str, float | None], sistema: str, prod_t_ha: float,
               extracao_hibrido: dict[str, float], exportacao_hibrido: dict[str, float],
               media_catalogo: dict[str, tuple[float, int]] | None = None) -> dict[str, DoseMicro]:
    """media_catalogo: nutriente -> (média de extração g/t, nº de híbridos)."""
    media_catalogo = media_catalogo or {}
    sis = "cerrado" if sistema == "cerrado" else "mg"
    out: dict[str, DoseMicro] = {}
    for n in MICROS_DOSE:
        teor = teores.get(n)
        cls = "sem análise" if teor is None else classe(teor, FAIXA_ADEQUADA[sis][n])
        if n in extracao_hibrido:
            coef, origem = extracao_hibrido[n], "híbrido"
        elif n in EXTRACAO_EMBRAPA:
            coef, origem = EXTRACAO_EMBRAPA[n], "Embrapa (CT 258)"
        elif n in media_catalogo:
            coef, origem = media_catalogo[n][0], f"média de {media_catalogo[n][1]} híbridos do catálogo"
        else:
            coef, origem = None, "sem referência"
        exp = exportacao_hibrido.get(n, EXPORTACAO_EMBRAPA.get(n))
        dose = coef * prod_t_ha / 1000 if coef is not None else 0.0
        out[n] = DoseMicro(n, teor, cls, coef, origem, exp * prod_t_ha / 1000 if exp is not None else None, dose)
    return out


def media_catalogo(hibridos: list) -> dict[str, tuple[float, int]]:
    """Média da extração (g/t) de cada micronutriente entre os híbridos do catálogo que a informam."""
    out = {}
    for n in MICROS_DOSE:
        vals = [h.extracao[n] for h in hibridos if n in h.extracao]
        if vals:
            out[n] = (sum(vals) / len(vals), len(vals))
    return out
