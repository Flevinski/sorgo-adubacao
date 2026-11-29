import pytest

from sorgo.recomendacao import (Entrada, classe_k_mg, classe_p_cerrado, classe_p_mg,
                                produtos, recomendar)


def test_exemplo_cerrado_bate_com_a_pagina():
    # Mesmo exemplo da calculadora em HTML: GO, argila 45%, P 7, K 55, soja antes.
    r = recomendar(Entrada(p_corretivo=True))
    assert r.sistema == "cerrado"
    assert r.classe_p == "médio" and r.classe_k == "médio"
    # corretiva (11-7)*18 = 72; manutenção 5*4,9 = 24,5; crédito (90-3,8*15)*50% = 16,5
    assert r.p2o5 == pytest.approx(72 + 5 * 2.14 * 2.29 - 16.5)
    # K médio faixa 4-6 = 40; crédito (80-3,8*20)*50% = 2
    assert r.k2o == pytest.approx(38)
    assert r.n_cobertura == 20  # 40 - 20 após soja
    assert r.calcario_t_ha == pytest.approx(1.157, abs=0.01)
    linhas, n_sem, _ = produtos(r, "formulado", "08-28-16")
    assert linhas[0][2] == pytest.approx(r.p2o5 / 0.28)
    assert n_sem == pytest.approx(linhas[0][2] * 0.08)


def test_mg_faixa_alta_sem_credito():
    e = Entrada(uf="MG", argila=30, p=15, k_mg_dm3=50, produtividade=7,
                antecessora="milho", analise_depois_antecessora=True)
    r = recomendar(e)
    assert r.sistema == "mg"
    assert r.classe_p == "médio"   # 15-35% argila: 12,1-20 = médio
    assert r.p2o5 == 60            # faixa 6-8, médio
    assert r.k2o == 60
    assert r.n_cobertura == 80     # sem redução (milho)
    assert r.credito_p == 0 and r.credito_k == 0


def test_k_alto_parcelado():
    r = recomendar(Entrada(uf="MG", k_mg_dm3=10, produtividade=7, argila=10, p2o5_antecessora=0, k2o_antecessora=0))
    assert r.k2o == 70 and r.k2o_semeadura == 35 and r.k2o_cobertura == 35  # arenoso


@pytest.mark.parametrize("argila,p,esperado", [(65, 2.7, "mb"), (65, 2.8, "b"), (40, 12, "m"),
                                               (40, 12.1, "bom"), (10, 46, "mbom")])
def test_classes_p_mg(argila, p, esperado):
    assert classe_p_mg(argila, p, "mehlich") == esperado


def test_classes_cerrado_e_k():
    assert classe_p_cerrado(45, 7, "mehlich") == "m"
    assert classe_p_cerrado(20, 36, "mehlich") == "mal"
    assert classe_p_cerrado(0, 15, "resina") == "ad"
    assert classe_k_mg(15) == "mb" and classe_k_mg(121) == "mbom"


def test_produtividade_invalida():
    with pytest.raises(ValueError):
        recomendar(Entrada(produtividade=0))


def test_exportacao_do_hibrido_muda_manutencao_cerrado():
    base = recomendar(Entrada())
    r = recomendar(Entrada(exportacao={"P2O5": 8.0}))
    # manutenção = 5 t x 8 kg/t em vez de 5 x 4,9
    assert r.p2o5 - base.p2o5 == pytest.approx(5 * (8.0 - 2.14 * 2.29))
    assert r.coef_exportacao["N"] == pytest.approx(17.92)  # não informado: padrão


def test_sem_analise_reposicao():
    nada = dict(sem_analise=True, argila=None, p=None, k_mg_dm3=None, ca=None, mg=None, h_al=None, zn=None,
                ca_subsuperficie=None, m_subsuperficie=None, p2o5_antecessora=0, k2o_antecessora=0)
    r = recomendar(Entrada(**nada))  # GO -> Cerrado: reposição = exportação
    assert r.p2o5 == pytest.approx(5 * 2.14 * 2.29) and r.k2o == pytest.approx(5 * 4)
    assert r.calcario_t_ha is None and r.gesso_indicado is None and r.zn_kg_ha == "sem dado"
    assert r.classe_p == "sem análise (reposição)" and any("Sem análise" in a for a in r.alertas)
    r = recomendar(Entrada(uf="MG", produtividade=7, **nada))
    assert r.p2o5 == pytest.approx(63) and r.k2o == pytest.approx(35)  # 7 x 9; 7 x 5 (interpolado)
    assert r.n_cobertura == 60  # N não depende da análise: 80 - 20 após soja


def test_fator_ph_escolhido_pelo_usuario():
    base = recomendar(Entrada())
    r = recomendar(Entrada(fator_ph={"N": 2.0, "P2O5": 1.5, "K2O": 1.0, "S": 1.25}))
    assert r.p2o5 == pytest.approx(base.p2o5 * 1.5) and r.k2o == base.k2o
    assert r.n_cobertura == base.n_cobertura * 2 and r.n_semeadura == base.n_semeadura * 2
    assert r.s_kg_ha == 30 * 1.25


def test_p_corretivo_desligado_por_padrao():
    r = recomendar(Entrada())
    # só manutenção: 5 t x 4,9 - crédito 16,5
    assert r.p2o5 == pytest.approx(5 * 2.14 * 2.29 - 16.5)
    assert any("corretiva desligada" in a and "72" in a for a in r.alertas)
