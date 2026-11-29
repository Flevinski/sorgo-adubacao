import pytest

from sorgo import ph


def test_conversao():
    assert ph.ph_em_agua(5.1, "cacl2") == (5.7, True)
    assert ph.ph_em_agua(5.8, "agua") == (5.8, False)


def test_tabela_e_interpolacao():
    assert ph.assimilacao(5.0, "N") == 50
    assert ph.assimilacao(5.25, "N") == pytest.approx(62.5)
    assert ph.assimilacao(4.0, "P2O5") == 30 and ph.assimilacao(7.5, "K2O") == 100
    assert ph.fator_correcao(5.0, "N") == 2.0 and ph.fator_correcao(6.5, "P2O5") == 1.0
