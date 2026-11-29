import pytest

from sorgo.antecessora import Registro, chave_safra, do_talhao, mais_recente, problemas


def test_chave_safra():
    assert chave_safra("2025/26") == (2025, 2026)
    assert chave_safra("2025/2026") == (2025, 2026)
    assert chave_safra("2026") == (2026, 2026)
    assert chave_safra("26") == (0, 0)


def test_unidades():
    assert Registro(1, 1, "2026/27", "soja", 63, "sc").prod_t == pytest.approx(3.78)
    assert Registro(1, 1, "2026/27", "milho", 9.5, "t").prod_t == 9.5
    assert Registro(1, 1, "2026/27", "milho", 9500, "kg").prod_t == 9.5


def test_ordem_e_mais_recente():
    regs = [Registro(1, 1, "2024/25", "milho"), Registro(2, 1, "2026/27", "soja"),
            Registro(3, 1, "2025/26", "soja"), Registro(4, 2, "2027", "pasto")]
    assert [r.id for r in do_talhao(regs, 1)] == [2, 3, 1]
    assert mais_recente(regs, 1).id == 2 and mais_recente(regs, 9) is None


def test_problemas():
    assert problemas(Registro(1, 1, "2026/27", "soja", 63)) == []
    p = problemas(Registro(1, 1, "2026/29", "xx", -1, "sc", s=400))
    assert len(p) == 4
