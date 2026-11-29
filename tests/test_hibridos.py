from datetime import date

from sorgo import hibridos


def test_catalogo_do_repositorio():
    hs, avisos = hibridos.carregar()
    nomes = [h.nome for h in hs]
    assert nomes == ["Oilema 1999", "Oilema 2012 HTP", "Oilema 2014 HTP", "Oilema 2017"]
    h = hs[0]
    assert h.ciclo_dias == 115 and h.ciclo_txt == "Precoce" and h.colheita == "115–120 dias"
    assert h.exportacao["N"] == 12.1 and h.exportacao["P2O5"] == 7.5 and h.exportacao["Zn"] == 36.47
    assert h.extracao["K2O"] == 37.1
    assert hs[1].exportacao == {} and any("2012 HTP" in a for a in avisos)
    assert hs[3].ciclo_dias == 100


def test_periodo_e_janela():
    ep = hibridos.carregar_epocas()
    assert hibridos.periodo_do_dia(date(2027, 2, 20)) == "Fev 3/4"
    j = hibridos.janela(ep, "Oilema 1999", "Tropical Alta", date(2027, 2, 20))
    assert j.classificacao == "Recomendado" and j.populacao == "200/220"
    assert hibridos.janela(ep, "Oilema 1999", "Tropical Alta", date(2027, 4, 20)).classificacao == "Não recomendado"
    assert hibridos.janela(ep, "Oilema 1999", "Tropical Alta", date(2026, 11, 5)).classificacao == "fora da grade"
    assert hibridos.janela(ep, "Oilema 2012 HTP", "Tropical Alta", date(2027, 2, 1)).classificacao.startswith("sem")
    assert hibridos.regioes_do_hibrido(ep, "Oilema 2014 HTP") == ["Tropical Alta", "Norte", "MATOPIBAPA"] or \
        set(hibridos.regioes_do_hibrido(ep, "Oilema 2014 HTP")) == {"Tropical Alta", "Norte", "MATOPIBAPA"}


def test_sugerir_regiao():
    assert hibridos.sugerir_regiao("GO", 750) == "Tropical Alta"
    assert hibridos.sugerir_regiao("GO", 600) == "Tropical Baixa"
    assert hibridos.sugerir_regiao("GO", None) is None
    assert hibridos.sugerir_regiao("BA", None) == "MATOPIBAPA"
    assert hibridos.sugerir_regiao("SP", 500) is None
