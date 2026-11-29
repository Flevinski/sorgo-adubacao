from openpyxl import Workbook

from sorgo import hibridos


def _planilha(tmp_path, linhas, colunas=hibridos.COLUNAS):
    wb = Workbook()
    ws = wb.active
    ws.title = "hibridos"
    ws.append(colunas)
    for l in linhas:
        ws.append(l)
    p = tmp_path / "h.xlsx"
    wb.save(p)
    return p


def test_modelo_do_repositorio_vazio():
    assert hibridos.carregar() == ([], [])


def test_le_coeficientes_e_valida(tmp_path):
    # Nomes fictícios, só para teste.
    p = _planilha(tmp_path, [
        ["HIB TESTE A", "Empresa X", 120, "16,5", 5, None, None, None, None, None, "ensaio"],
        ["HIB TESTE B", None, None],            # sem ciclo: ignorado
        ["hib teste a", None, 100],             # repetido
        ["HIB TESTE C", None, 110, "abc"],      # coeficiente inválido
    ])
    hs, avisos = hibridos.carregar(p)
    assert [h.nome for h in hs] == ["HIB TESTE A", "HIB TESTE C"]
    a = hs[0]
    assert a.ciclo_dias == 120 and a.empresa == "Empresa X" and a.fonte == "ensaio"
    assert a.exportacao == {"N": 16.5, "P2O5": 5.0} and a.extracao == {}
    assert len(avisos) == 3


def test_coluna_obrigatoria(tmp_path):
    p = _planilha(tmp_path, [["X"]], colunas=["hibrido"])
    hs, avisos = hibridos.carregar(p)
    assert hs == [] and "ciclo_dias" in avisos[0]
