from datetime import date, timedelta

import pytest

from sorgo import agua


def serie_constante(a0=2001, a1=2010, mm=5.0):
    d, out = date(a0, 1, 1), {}
    while d <= date(a1, 12, 31):
        out[d] = mm
        d += timedelta(days=1)
    return out


def test_eto_fao56_exemplo_18():
    # FAO-56, Exemplo 18 (Bruxelas, 6 de julho): ETo ≈ 3,9 mm/dia
    eto = agua.eto_pm(21.5, 12.3, 22.07, 2.078, 50.8, 100, date(2026, 7, 6), ea=1.409)
    assert eto == pytest.approx(3.9, abs=0.05)


def test_fenologia_igual_planilha():
    # Mesmos valores da aba Agua_DAE (Oilema 1999 e 2017)
    f = agua.fenologia(63, 54)
    assert [round(d, 1) for _, d in f.marcos()] == [0, 14, 21, 32.7, 49, 50.5, 54, 64, 74, 97]
    f = agua.fenologia(50, 41)
    assert round(f.estadio3, 1) == 25.9 and f.maturidade == 84


def test_fenologia_fora_de_ordem():
    with pytest.raises(ValueError):
        agua.fenologia(63, 54, agua.Premissas(estadio4_antes_emissao=1))  # est. 4 depois do 5


def test_kc_segmentos():
    p = agua.Premissas()
    f = agua.fenologia(63, 54, p)
    assert agua.kc(5, f, p) == p.kc_ini
    assert agua.kc(f.estadio5 + 1, f, p) == p.kc_mid
    assert agua.kc(f.maturidade - 1e-9, f, p) == pytest.approx(p.kc_end)
    assert agua.kc(f.maturidade, f, p) == 0 and agua.kc(-1, f, p) == 0
    meio = (f.estadio2 + f.estadio5) / 2
    assert agua.kc(meio, f, p) == pytest.approx((p.kc_ini + p.kc_mid) / 2)


def test_demanda_eto_constante():
    f = agua.fenologia(63, 54)
    dem = agua.demanda(serie_constante(), date(2027, 2, 20), f)
    assert dem.anos == list(range(2001, 2011))
    esperado = sum(agua.kc(d + 0.5, f) for d in range(97)) * 5.0
    assert dem.media == pytest.approx(esperado)
    assert sum(mm for *_, mm in dem.por_periodo) == pytest.approx(esperado)
    assert dem.diaria[0].etc == pytest.approx(0.4 * 5.0)


def test_demanda_falhas():
    s = serie_constante()
    for k in range(2):  # até 3 falhas: preenche
        s.pop(date(2003, 3, 1) + timedelta(days=k))
    for k in range(10):  # mais de 3: descarta o ano
        s.pop(date(2005, 3, 1) + timedelta(days=k))
    dem = agua.demanda(s, date(2027, 2, 20), agua.fenologia(63, 54))
    assert 2003 in dem.anos and 2005 not in dem.anos and dem.anos_descartados == 1


def test_json_nasa():
    js = {"geometry": {"coordinates": [-50.9, -17.8, 750.0]},
          "parameters": {"ALLSKY_SFC_SW_DWN": {"units": "MJ/m^2/day"}},
          "properties": {"parameter": {
              "T2M_MAX": {"20200101": 30.0, "20200102": -999.0},
              "T2M_MIN": {"20200101": 20.0, "20200102": 19.0},
              "RH2M": {"20200101": 70.0, "20200102": 75.0},
              "WS2M": {"20200101": 2.0, "20200102": 1.5},
              "ALLSKY_SFC_SW_DWN": {"20200101": 20.0, "20200102": 18.0}}}}
    out = agua.ler_json_nasa(js, -17.8)
    assert list(out) == [date(2020, 1, 1)]
    assert out[date(2020, 1, 1)] == pytest.approx(
        agua.eto_pm(30, 20, 20, 2, -17.8, 750, date(2020, 1, 1), ur_media=70))
    js["parameters"]["ALLSKY_SFC_SW_DWN"]["units"] = "kW-hr/m^2/day"
    out_kwh = agua.ler_json_nasa(js, -17.8)
    assert out_kwh[date(2020, 1, 1)] > out[date(2020, 1, 1)]  # 20 kWh = 72 MJ


def test_csv_eto():
    txt = "Data;ETo (mm)\n2020-01-01;4,5\n02/01/2020;-999\n03/01/2020;5.1\n"
    assert agua.ler_csv_eto(txt) == {date(2020, 1, 1): 4.5, date(2020, 1, 3): 5.1}


def test_url_e_periodo():
    f = agua.fenologia(63, 54)
    ini, fim = agua.periodo_download(date(2027, 2, 20), f, 20, hoje=date(2026, 11, 28))
    assert ini == date(2007, 1, 1)
    assert fim == date(2026, 2, 20) + timedelta(days=5 + 97)
    assert "T2M_MAX" in agua.url_nasa(-17.8, -50.9, ini, fim)
