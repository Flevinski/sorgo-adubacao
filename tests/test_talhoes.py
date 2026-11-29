from datetime import date

from sorgo.hibridos import Hibrido
from sorgo.talhoes import Campos, validar

CAT = [Hibrido("HIB TESTE", 100)]  # nome fictício, só para teste


def campos(i=1, **kw):
    base = dict(id=i, nome=f"T{i}", area_ha=50.0, plantio=date(2027, 2, 20), prod_sc=90.0,
                hibrido_nome="X", ciclo=115)
    base.update(kw)
    return Campos(**base)


def test_valido_e_conversao():
    ok, erros = validar([campos()], [])
    assert erros == {} and ok[0].prod_t == 90 * 60 / 1000 and ok[0].chave == "t1"


def test_catalogo_define_ciclo():
    ok, _ = validar([campos(hibrido_catalogo="HIB TESTE", ciclo=None)], CAT)
    assert ok[0].ciclo == 100 and ok[0].hibrido == "HIB TESTE" and ok[0].hibrido_cadastrado


def test_problemas_por_talhao():
    ok, erros = validar([
        campos(1),
        campos(2, nome="t1"),                        # repetido (sem diferenciar maiúsculas)
        campos(3, area_ha=None, ciclo=None),
        campos(4, nome=" ", plantio=None, prod_sc=5),
    ], CAT)
    assert ok == []  # T1 também fica de fora: o nome dele está repetido
    assert "repetido" in erros[1][0] and "repetido" in erros[2][0]
    assert any("área" in p for p in erros[3]) and any("ciclo" in p for p in erros[3])
    assert len(erros[4]) == 3


def test_renomear_mantem_chave():
    a, _ = validar([campos(7, nome="Gleba A")], [])
    b, _ = validar([campos(7, nome="Gleba A1")], [])
    assert a[0].chave == b[0].chave == "t7"
