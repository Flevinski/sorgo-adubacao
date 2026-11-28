"""Coordenadas dos municípios brasileiros.

Dados: kelvins/municipios-brasileiros (licença MIT), https://github.com/kelvins/municipios-brasileiros
"""
from __future__ import annotations

import csv
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parent.parent / "data" / "municipios.csv"


def carregar() -> list[dict]:
    with ARQUIVO.open(encoding="utf-8") as f:
        return [
            {"codigo_ibge": r["codigo_ibge"], "municipio": r["municipio"], "uf": r["uf"],
             "lat": float(r["latitude"]), "lon": float(r["longitude"])}
            for r in csv.DictReader(f)
        ]


def por_uf(lista: list[dict], uf: str) -> list[dict]:
    return [m for m in lista if m["uf"] == uf]
