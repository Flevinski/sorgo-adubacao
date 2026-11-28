from datetime import date
from pathlib import Path

import pytest

from sorgo import ana

DADOS = Path(__file__).parent / "dados"


def test_serie_real_fev_2024():
    # Fevereiro/2024 da estação 1750008 (Fazenda Paraíso, Rio Verde-GO), como a ANA devolve.
    s = ana.ler_serie((DADOS / "ana_serie.xml").read_bytes())
    fev = {d: v for d, v in s.items() if d.year == 2024}
    assert len(fev) == 29  # dias 30 e 31 vazios são ignorados
    assert sum(fev.values()) == pytest.approx(211.2)  # bate com o Total do mês na ANA
    assert s[date(2024, 2, 6)] == 34.8


def test_consistido_prevalece_sobre_bruto():
    s = ana.ler_serie((DADOS / "ana_serie.xml").read_bytes())
    jan = {d: v for d, v in s.items() if d.year == 2000}
    assert len(jan) == 30 and set(jan.values()) == {1.0}  # nível 2; dia 31 vazio = falha


def test_inventario_filtra_estado_e_candidatas():
    est = ana.ler_inventario((DADOS / "ana_inventario.xml").read_bytes(), "GO")
    assert [e.codigo for e in est] == ["1750008", "1750005", "1750034"]  # sem a de MS
    c = ana.candidatas(est, -17.7923, -50.9192, ano_plantio=2027, anos=20)
    # 1750005 parou em 1978: fora. Mais próxima primeiro.
    assert [e.codigo for e in c] == ["1750034", "1750008"]
    assert c[1].distancia_km == pytest.approx(38, abs=2)
