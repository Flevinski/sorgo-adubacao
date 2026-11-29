"""pH do solo: conversão aproximada CaCl2 -> água e assimilação de nutrientes por faixa de pH.

Assimilação: Quadro 1 de Lopes & Guilherme, "Uso eficiente de fertilizantes e corretivos agrícolas:
aspectos agronômicos", Boletim Técnico 4, ANDA, 3ª ed., 2000, citando EMBRAPA (1980). O quadro
não diz o método do pH; o boletim trabalha com pH em água, que é o que se assume aqui.

Conversão: em média o pH em CaCl2 0,01 mol/L é 0,6 unidade menor que o pH em água
(Ciência Rural, 1996, r² = 0,96; 0,58 em PAB 25(4), 1990). A diferença varia com o solo: é aproximada.
"""
from __future__ import annotations

DIF_CACL2_AGUA = 0.6

PH_TABELA = [4.5, 5.0, 5.5, 6.0, 6.5, 7.0]
ASSIMILACAO = {  # % do nutriente aplicado/disponível assimilado pela planta
    "N": [20, 50, 75, 100, 100, 100],
    "P2O5": [30, 32, 40, 50, 100, 100],
    "K2O": [30, 35, 70, 90, 100, 100],
    "S": [40, 80, 100, 100, 100, 100],
    "Ca": [20, 40, 50, 67, 83, 100],
    "Mg": [20, 40, 50, 70, 80, 100],
}


def ph_em_agua(ph: float, metodo: str) -> tuple[float, bool]:
    """Retorna (pH em água, se foi convertido de forma aproximada)."""
    if metodo == "cacl2":
        return round(ph + DIF_CACL2_AGUA, 2), True
    return ph, False


def assimilacao(ph_agua: float, nutriente: str) -> float:
    """% de assimilação no pH dado. Entre os pontos do quadro, interpolação linear (premissa);
    abaixo de 4,5 vale o valor de 4,5; acima de 7,0, 100%."""
    ys = ASSIMILACAO[nutriente]
    if ph_agua <= PH_TABELA[0]:
        return float(ys[0])
    if ph_agua >= PH_TABELA[-1]:
        return float(ys[-1])
    for (x0, x1), (y0, y1) in zip(zip(PH_TABELA, PH_TABELA[1:]), zip(ys, ys[1:])):
        if x0 <= ph_agua <= x1:
            return y0 + (y1 - y0) * (ph_agua - x0) / (x1 - x0)
    return 100.0


def fator_correcao(ph_agua: float, nutriente: str) -> float:
    """Fator proposto = 100 / assimilação. Ex.: 50% -> 2,0."""
    return round(100 / assimilacao(ph_agua, nutriente), 2)
