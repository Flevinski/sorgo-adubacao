from datetime import date, timedelta

import pytest

from sorgo import chuva


def serie_constante(a0=2001, a1=2010, mm=4.0):
    d, out = date(a0, 1, 1), {}
    while d <= date(a1, 12, 31):
        out[d] = mm
        d += timedelta(days=1)
    return out


def test_estatisticas_janela():
    est = chuva.estatisticas(serie_constante(), date(2027, 2, 20), 100)
    assert est.anos == list(range(2001, 2011))
    assert est.mediana == pytest.approx(400)
    assert est.ano_seco == pytest.approx(400)
    assert sum(est.mensal.values()) == pytest.approx(400)


def test_falhas_descartam_ano():
    s = serie_constante()
    for k in range(10):
        s.pop(date(2005, 3, 1) + timedelta(days=k))
    est = chuva.estatisticas(s, date(2027, 2, 20), 100)
    assert 2005 not in est.anos and est.anos_descartados == 1


def test_json_nasa_com_falha():
    js = {"properties": {"parameter": {"PRECTOTCORR": {"20200101": 1.5, "20200102": -999.0}}},
          "header": {"fill_value": -999.0}}
    assert chuva.ler_json_nasa(js) == {date(2020, 1, 1): 1.5}


def test_csv_nasa_e_inmet():
    nasa = "-BEGIN HEADER-\nx\n-END HEADER-\nYEAR,MO,DY,PRECTOTCORR\n2020,1,1,2.5\n2020,1,2,-999\n"
    assert chuva.ler_csv(nasa) == {date(2020, 1, 1): 2.5}
    inmet = "Data Medicao;PRECIPITACAO TOTAL, DIARIO(mm)\n2020-01-01;12,4\n02/01/2020;0\n"
    assert chuva.ler_csv(inmet) == {date(2020, 1, 1): 12.4, date(2020, 1, 2): 0.0}


def test_periodo_download():
    ini, fim = chuva.periodo_download(date(2027, 2, 20), 115, 20, hoje=date(2026, 11, 28))
    assert ini == date(2007, 1, 1)
    assert fim == date(2026, 2, 20) + timedelta(days=115)
    url = chuva.url_nasa(-17.79, -50.92, ini, fim)
    assert "parameters=PRECTOTCORR" in url and "start=20070101" in url
