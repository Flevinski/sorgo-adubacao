from datetime import date

import pandas as pd

from sorgo.hibridos import Hibrido
from sorgo.talhoes import (ANTECESSORAS, C_ANT, C_AREA, C_CICLO, C_DATA, C_EPOCA, C_HIB, C_NOME, C_PROD, C_SIS,
                           COLUNAS, EPOCAS, SISTEMAS, exemplo, validar)

CAT = [Hibrido("HIB TESTE", 100)]  # nome fictício, só para teste


def linha(**kw):
    base = {C_NOME: "T1", C_AREA: 50.0, C_EPOCA: EPOCAS["safrinha"], C_ANT: ANTECESSORAS["soja"],
            C_DATA: date(2027, 2, 20), C_PROD: 90.0, C_SIS: SISTEMAS["auto"], C_HIB: "X", C_CICLO: 115}
    base.update(kw)
    return base


def test_exemplo_valido():
    ok, erros = validar(exemplo(date(2027, 2, 20)), [])
    assert erros == [] and ok[0].nome == "Talhão 1" and ok[0].prod_t == 83 * 60 / 1000


def test_catalogo_define_ciclo():
    ok, _ = validar(pd.DataFrame([linha(**{C_HIB: "hib teste", C_CICLO: None})]), CAT)
    assert ok[0].ciclo == 100 and ok[0].hibrido == "HIB TESTE" and ok[0].hibrido_cadastrado


def test_erros_por_linha_e_vazias_ignoradas():
    df = pd.DataFrame([
        linha(),
        linha(),                                            # nome repetido
        linha(**{C_NOME: "T3", C_AREA: 0, C_CICLO: None}),  # área zero e sem ciclo
        {c: None for c in COLUNAS},                         # linha vazia
        linha(**{C_NOME: "T4", C_EPOCA: None, C_PROD: 5}),
    ])
    ok, erros = validar(df, CAT)
    assert [t.nome for t in ok] == ["T1"]
    assert len(erros) == 3
    assert "repetido" in erros[0] and "área" in erros[1] and "ciclo" in erros[1]
    assert "época" in erros[2] and "produtividade" in erros[2]


def test_chave_estavel():
    ok, _ = validar(pd.DataFrame([linha(**{C_NOME: "Gleba A / 3"})]), [])
    assert ok[0].chave == "gleba_a_3"
