"""Leitura de coordenadas GPS digitadas pelo usuário.

Aceita graus decimais (-17.7923 ou -17,7923) e graus/minutos/segundos
(17°47'32"S, 17 47 32 S, 50°55'9.1"W/O). Hemisfério S/W/O torna o valor negativo.
"""
from __future__ import annotations

import re

# Limites aproximados do território brasileiro, com folga.
LAT_MIN, LAT_MAX = -34.0, 5.5
LON_MIN, LON_MAX = -74.5, -28.5


def ler(texto: str, eixo: str) -> float:
    """Converte o texto em graus decimais. eixo = 'lat' ou 'lon'. Levanta ValueError se inválido."""
    t = texto.strip().upper().replace(",", ".")
    if not t:
        raise ValueError("vazio")
    hemis = re.findall(r"[NSEWOL]", t)
    if len(hemis) > 1:
        raise ValueError("mais de uma letra de hemisfério")
    h = hemis[0] if hemis else ""
    if eixo == "lat" and h in ("E", "W", "O", "L"):
        raise ValueError("latitude com letra de longitude")
    if eixo == "lon" and h in ("N", "S"):
        raise ValueError("longitude com letra de latitude")
    nums = re.findall(r"-?\d+(?:\.\d+)?", t)
    if not 1 <= len(nums) <= 3:
        raise ValueError("formato não reconhecido")
    partes = [float(n) for n in nums]
    neg = partes[0] < 0 or h in ("S", "W", "O")
    g = abs(partes[0])
    m = partes[1] if len(partes) > 1 else 0.0
    s = partes[2] if len(partes) > 2 else 0.0
    if len(partes) > 1 and (m >= 60 or s >= 60 or g != int(g)):
        raise ValueError("minutos/segundos inválidos")
    v = g + m / 60 + s / 3600
    v = -v if neg else v
    lo, hi = (LAT_MIN, LAT_MAX) if eixo == "lat" else (LON_MIN, LON_MAX)
    if not lo <= v <= hi:
        raise ValueError("fora do Brasil")
    return round(v, 6)
