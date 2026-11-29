import numpy as np
import pytest

from sorgo import fertilizantes as f
from sorgo import micros
from sorgo.recomendacao import Entrada, recomendar


def test_dose_e_a_extracao_do_hibrido():
    d = micros.recomendar({"Zn": 3.0}, "cerrado", 5.0, {"Zn": 74.35}, {})
    assert d["Zn"].dose == pytest.approx(74.35 * 5 / 1000) and d["Zn"].origem == "híbrido"
    assert d["Zn"].classe == "acima da faixa adequada"  # a análise não muda a dose


def test_sem_hibrido_usa_embrapa_ct258():
    d = micros.recomendar({}, "mg", 6.53, {}, {})
    assert d["Zn"].dose == pytest.approx(0.386) and d["Zn"].origem == "Embrapa (CT 258)"
    assert d["Cu"].dose == pytest.approx(0.06668) and d["Mn"].dose == pytest.approx(0.632)
    assert d["B"].dose == 0 and d["B"].origem == "sem referência"
    assert "Fe" not in d


def test_sem_embrapa_usa_media_do_catalogo():
    from sorgo import hibridos
    cat, _ = hibridos.carregar()
    media = micros.media_catalogo(cat)
    assert media["B"][0] == pytest.approx((18.51 + 16.7 + 20.3) / 3) and media["B"][1] == 3
    d = micros.recomendar({}, "cerrado", 5.0, {}, {}, media)
    assert d["B"].origem == "média de 3 híbridos do catálogo"
    assert d["B"].dose == pytest.approx(media["B"][0] * 5 / 1000)
    assert d["Zn"].origem == "Embrapa (CT 258)"  # Embrapa vem antes da média do catálogo


def test_recomendar_traz_micros():
    r = recomendar(Entrada(zn=0.8, extracao={"Cu": 12.87, "B": 18.51}))
    assert r.micros["Cu"].dose == pytest.approx(12.87 * 5 / 1000)
    assert r.micros["B"].origem == "híbrido"
    assert r.micros["Mn"].origem == "Embrapa (CT 258)"
    assert r.micros["Zn"].classe == "abaixo da faixa adequada"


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
