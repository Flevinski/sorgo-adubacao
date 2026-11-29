import io

import pandas as pd
import pytest

from sorgo import solo
from sorgo.recomendacao import Entrada, recomendar

LAUDO = """LABORATÓRIO DE ANÁLISE DE SOLOS - LAUDO 123
Amostra: Talhão 1   Profundidade 0-20 cm
pH CaCl2 5,1
P (Mehlich-1) mg/dm3 7,2
P rem mg/L 25,0
K mg/dm3 55
Ca cmolc/dm3 2,8
Mg cmolc/dm3 0,9
Al cmolc/dm3 0,1
H+Al cmolc/dm3 4,2
Ca/Mg 3,1
Saturação por bases (V%) 47
Zn mg/dm3 1,4
Argila g/kg 450
"""


def test_texto_de_laudo():
    r = solo.ler_texto_laudo(LAUDO)
    a = r.analise
    assert (a.p, a.k, a.ca, a.mg, a.h_al, a.zn, a.argila) == (7.2, 55, 2.8, 0.9, 4.2, 1.4, 45.0)
    assert a.extrator_p == "mehlich" and a.completa
    assert "P rem" not in r.encontrados["p"]


def test_conversoes_de_unidade():
    a = solo.ler_texto_laudo("K cmolc/dm3 0,14\nCa mmolc/dm3 28\nArgila % 45\nP resina mg/dm3 12").analise
    assert a.k == pytest.approx(0.14 * 391) and a.ca == 2.8 and a.argila == 45 and a.extrator_p == "resina"
    assert a.p == 12


def test_pdf_de_verdade():
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i, linha in enumerate(LAUDO.splitlines()):
        c.drawString(50, 800 - 15 * i, linha)
    c.save()
    buf.seek(0)
    a = solo.ler_pdf(buf).analise
    assert a.p == 7.2 and a.k == 55 and a.argila == 45.0


def test_excel_modelo_e_leitura(tmp_path):
    p = tmp_path / "m.xlsx"
    p.write_bytes(solo.modelo_excel(["Talhão 1", "Gleba B"]))
    df = pd.read_excel(p, sheet_name="analises", dtype=object)
    assert list(df["talhao"]) == ["Talhão 1", "Gleba B"]
    df.loc[0, ["argila_pct", "p_mg_dm3", "k_mg_dm3", "ca_cmolc_dm3", "mg_cmolc_dm3", "h_al_cmolc_dm3"]] = \
        [45, "7,2", 55, 2.8, 0.9, 4.2]
    df.loc[2] = {"talhao": "Inexistente"}
    df.to_excel(p, sheet_name="analises", index=False)
    res, avisos = solo.ler_excel(p, ["Talhão 1", "Gleba B"])
    assert res["Talhão 1"].completa and res["Talhão 1"].p == 7.2
    assert not res["Gleba B"].completa  # sem valores
    assert "Inexistente" in avisos[0]


def test_validacao():
    a = solo.Analise(argila=120, p=7, k=55, ca=2.8, mg=0.9, h_al=4.2)
    assert any("Argila" in x for x in a.problemas())


def test_recomendacao_sem_subsuperficie_e_sem_zn():
    r = recomendar(Entrada(ca_subsuperficie=None, m_subsuperficie=None, zn=None))
    assert r.gesso_indicado is None and r.micros["Zn"].classe == "sem análise"


def test_micronutrientes_no_laudo_e_no_excel(tmp_path):
    t = "B (água quente) mg/dm3 0,32\nCu mg/dm3 1,1\nFe mg/dm3 45\nManganês mg/dm3 12,3"
    a = solo.ler_texto_laudo(t).analise
    assert (a.b, a.cu, a.fe, a.mn) == (0.32, 1.1, 45.0, 12.3)
    p = tmp_path / "m.xlsx"
    p.write_bytes(solo.modelo_excel(["T1"]))
    df = pd.read_excel(p, sheet_name="analises", dtype=object)
    df.loc[0, ["argila_pct", "p_mg_dm3", "k_mg_dm3", "ca_cmolc_dm3", "mg_cmolc_dm3", "h_al_cmolc_dm3",
               "b_mg_dm3", "mn_mg_dm3"]] = [45, 7, 55, 2.8, 0.9, 4.2, "0,3", 12]
    df.to_excel(p, sheet_name="analises", index=False)
    res, _ = solo.ler_excel(p, ["T1"])
    assert res["T1"].b == 0.3 and res["T1"].mn == 12 and res["T1"].cu is None and res["T1"].completa


@pytest.mark.parametrize("linha,ph,metodo", [
    ("pH CaCl2 5,1", 5.1, "cacl2"), ("pH (H2O) 5,8", 5.8, "agua"), ("pH em água 6,0", 6.0, "agua"),
    ("pH CaCl2 0,01 M 4,9", 4.9, "cacl2"),
])
def test_ph_no_laudo(linha, ph, metodo):
    a = solo.ler_texto_laudo(linha).analise
    assert a.ph == ph and a.ph_metodo == metodo


def test_ph_smp_ignorado():
    assert solo.ler_texto_laudo("pH SMP 6,2").analise.ph is None


def test_laudo_completo_le_ph():
    assert solo.ler_texto_laudo(LAUDO).analise.ph == 5.1
