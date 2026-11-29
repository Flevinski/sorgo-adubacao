import numpy as np
import pytest

from sorgo import fertilizantes as f
from sorgo import micros
from sorgo.recomendacao import Entrada, recomendar


def test_classes_cerrado():
    faixa = micros.FAIXA_ADEQUADA["cerrado"]["Zn"]  # 1,1–1,6
    assert micros.classe(0.9, faixa) == "baixo"
    assert micros.classe(1.4, faixa) == "médio"
    assert micros.classe(2.0, faixa) == "alto"


def test_vale_a_maior_dose():
    # Zn baixo: corretiva 5 kg/ha > extração; Zn alto com híbrido: vale a extração
    d = micros.recomendar({"Zn": 0.5}, "cerrado", 5.0, {"Zn": 74.35}, {})
    assert d["Zn"].dose == pytest.approx(5.0) and d["Zn"].criterio == "análise de solo"
    d = micros.recomendar({"Zn": 3.0}, "cerrado", 5.0, {"Zn": 74.35}, {})
    assert d["Zn"].dose == pytest.approx(74.35 * 5 / 1000) and d["Zn"].criterio == "extração do híbrido"
    d = micros.recomendar({"Zn": 1.4}, "cerrado", 5.0, {}, {})
    assert d["Zn"].dose == pytest.approx(0.25 * 5.0)


def test_sem_analise_usa_extracao_e_fe_fica_fora():
    d = micros.recomendar({}, "mg", 5.0, {"B": 18.51, "Fe": 5529.25}, {})
    assert "Fe" not in d
    assert d["B"].dose == pytest.approx(18.51 * 5 / 1000)
    assert d["Cu"].dose == 0 and d["Cu"].classe == "sem análise"


def test_recomendar_traz_micros():
    r = recomendar(Entrada(zn=0.8, b=0.6, cu=None, mn=3.0, extracao={"Cu": 12.87}))
    assert r.micros["Zn"].classe == "baixo" and r.micros["B"].classe == "alto"
    assert r.micros["Cu"].dose == pytest.approx(12.87 * 5 / 1000)


def test_nnls_bate_com_solucao_exata():
    a = np.array([[1.0, 0], [0, 2.0], [1, 1]])
    x = f.nnls(a, a @ np.array([3.0, 4.0]))
    assert x == pytest.approx([3, 4])
    assert (f.nnls(np.array([[1.0, 1.0]]), np.array([-1.0])) >= 0).all()


def test_fechamento_exato_com_fontes_simples():
    L = {p["nome"]: p for p in f.lista_padrao().values()}
    alvos = f.Alvos(n_plantio=11, n_cobertura=45, p2o5=52, k2o_plantio=60, k2o_cobertura=0, s=0,
                    micros={"Zn": 1.75})
    fe = f.fechar(alvos, [("semeadura", L["MAP"]), ("semeadura", L["Cloreto de potássio"]),
                          ("cobertura", L["Ureia"]), ("semeadura", L["Sulfato de zinco"])])
    doses = {p: q for _, p, q in fe.doses}
    assert doses["MAP"] == pytest.approx(100) and doses["Cloreto de potássio"] == pytest.approx(100)
    assert doses["Ureia"] == pytest.approx(100) and doses["Sulfato de zinco"] == pytest.approx(5)
    assert all(b["Situação"] in ("ok", "sem recomendação") for b in fe.balanco)


def test_avisa_o_que_falta():
    L = {p["nome"]: p for p in f.lista_padrao().values()}
    alvos = f.Alvos(25, 60, 50, 40, 0, 30, {"B": 1.0})
    fe = f.fechar(alvos, [("semeadura", L["MAP"]), ("cobertura", L["Ureia"])])
    sit = {b["Item"]: b["Situação"] for b in fe.balanco}
    assert sit["B"] == "falta" and sit["K₂O no plantio"] == "falta"
    assert any(a.startswith("B:") for a in fe.alertas)
    assert f.fechar(alvos, []).alertas
