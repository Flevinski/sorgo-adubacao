import pytest

from sorgo.coordenadas import ler


@pytest.mark.parametrize("txt,eixo,esperado", [
    ("-17.7923", "lat", -17.7923),
    ("-17,7923", "lat", -17.7923),
    ("17°47'32\"S", "lat", -(17 + 47 / 60 + 32 / 3600)),
    ("17 47 32 S", "lat", -(17 + 47 / 60 + 32 / 3600)),
    ("50°55'9,1\"O", "lon", -(50 + 55 / 60 + 9.1 / 3600)),
    ("50 55 9.1 W", "lon", -(50 + 55 / 60 + 9.1 / 3600)),
    ("-50.9192", "lon", -50.9192),
    ("2.82 N", "lat", 2.82),
])
def test_formatos(txt, eixo, esperado):
    assert ler(txt, eixo) == pytest.approx(esperado, abs=1e-6)


@pytest.mark.parametrize("txt,eixo", [
    ("", "lat"), ("abc", "lat"), ("17.79", "lat"),  # 17,79° N fica fora do Brasil
    ("-50.9", "lat"),          # fora do Brasil
    ("17 75 00 S", "lat"),     # minutos >= 60
    ("50 55 9 S", "lon"),      # letra de latitude
    ("-17 S W", "lat"),
])
def test_invalidos(txt, eixo):
    with pytest.raises(ValueError):
        ler(txt, eixo)
