"""Análises de solo: campos, validação, leitura de Excel e leitura (aproximada) de PDF de laboratório."""
from __future__ import annotations

import io
import re
from dataclasses import asdict, dataclass, field

import pandas as pd

FAZENDA = "__fazenda__"  # chave da análise média da fazenda

# (campo, rótulo, unidade, mínimo, máximo, obrigatório)
CAMPOS = [
    ("ph", "pH", "", 3, 9, False),
    ("argila", "Argila", "%", 0, 100, True),
    ("p", "P", "mg/dm³", 0, 500, True),
    ("k", "K", "mg/dm³", 0, 2000, True),
    ("ca", "Ca", "cmolc/dm³", 0, 30, True),
    ("mg", "Mg", "cmolc/dm³", 0, 30, True),
    ("h_al", "H+Al", "cmolc/dm³", 0, 30, True),
    ("zn", "Zinco (Zn)", "mg/dm³", 0, 100, False),
    ("b", "Boro (B)", "mg/dm³", 0, 20, False),
    ("cu", "Cobre (Cu)", "mg/dm³", 0, 100, False),
    ("fe", "Ferro (Fe)", "mg/dm³", 0, 1000, False),
    ("mn", "Manganês (Mn)", "mg/dm³", 0, 500, False),
    ("ca_20_40", "Ca 20–40 cm", "cmolc/dm³", 0, 30, False),
    ("m_20_40", "m% 20–40 cm", "%", 0, 100, False),
]
ROTULO = {c[0]: c[1] for c in CAMPOS}
EXTRATORES = {"mehlich": "Mehlich-1", "resina": "Resina"}
METODOS_PH = {"cacl2": "CaCl₂", "agua": "Água (H₂O)"}


@dataclass
class Analise:
    ph: float | None = None
    ph_metodo: str = "cacl2"
    argila: float | None = None
    extrator_p: str = "mehlich"
    p: float | None = None
    k: float | None = None          # sempre em mg/dm³
    ca: float | None = None
    mg: float | None = None
    h_al: float | None = None
    zn: float | None = None
    b: float | None = None
    cu: float | None = None
    fe: float | None = None
    mn: float | None = None
    ca_20_40: float | None = None
    m_20_40: float | None = None
    origem: str = "digitada"

    def problemas(self) -> list[str]:
        out = []
        for campo, rot, un, lo, hi, obrig in CAMPOS:
            v = getattr(self, campo)
            if v is None:
                if obrig:
                    out.append(f"{rot}: falta o valor")
            elif not lo <= v <= hi:
                out.append(f"{rot}: {v:g} fora de {lo}–{hi} {un}".rstrip())
        if self.ph_metodo not in METODOS_PH:
            out.append("método do pH: CaCl₂ ou água")
        if self.extrator_p not in EXTRATORES:
            out.append("extrator de P: use Mehlich-1 ou Resina")
        return out

    @property
    def completa(self) -> bool:
        return not self.problemas()

    def como_dict(self) -> dict:
        return asdict(self)


def _num(v) -> float | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    t = str(v).strip().replace(",", ".")
    if not t or t.lower() in ("nan", "-", "nd", "n.d."):
        return None
    return float(t)


# ------------------------------------------------------------------ Excel
COLUNAS_EXCEL = ["talhao", "ph", "ph_metodo", "argila_pct", "extrator_p", "p_mg_dm3", "k_mg_dm3", "ca_cmolc_dm3", "mg_cmolc_dm3",
                 "h_al_cmolc_dm3", "zn_mg_dm3", "b_mg_dm3", "cu_mg_dm3", "fe_mg_dm3", "mn_mg_dm3",
                 "ca_20_40_cmolc_dm3", "m_20_40_pct"]
_MAPA_EXCEL = {"ph": "ph", "argila_pct": "argila", "p_mg_dm3": "p", "k_mg_dm3": "k", "ca_cmolc_dm3": "ca", "mg_cmolc_dm3": "mg",
               "h_al_cmolc_dm3": "h_al", "zn_mg_dm3": "zn",
               "b_mg_dm3": "b", "cu_mg_dm3": "cu", "fe_mg_dm3": "fe", "mn_mg_dm3": "mn", "ca_20_40_cmolc_dm3": "ca_20_40", "m_20_40_pct": "m_20_40"}


def modelo_excel(nomes_talhoes: list[str]) -> bytes:
    """Planilha modelo: uma linha por talhão (ou uma linha FAZENDA para a média)."""
    linhas = [{"talhao": n, "ph_metodo": "CaCl2", "extrator_p": "Mehlich-1"} for n in nomes_talhoes] or \
        [{"talhao": "FAZENDA", "ph_metodo": "CaCl2", "extrator_p": "Mehlich-1"}]
    df = pd.DataFrame(linhas, columns=COLUNAS_EXCEL)
    instr = pd.DataFrame({"Instruções": [
        "Uma linha por talhão, com o nome igual ao cadastrado no app (aba 2).",
        "Para a média da fazenda, use uma única linha com talhao = FAZENDA.",
        "Argila em % (se o laudo vier em g/kg, divida por 10).",
        "K em mg/dm³ (se vier em cmolc/dm³, multiplique por 391).",
        "Ca, Mg e H+Al em cmolc/dm³ (se vier em mmolc/dm³, divida por 10).",
        "extrator_p: Mehlich-1 ou Resina. ph_metodo: CaCl2 ou Agua (pH opcional).",
        "Micronutrientes (Zn, B, Cu, Fe, Mn) em mg/dm³ e camada 20–40 cm são opcionais.",
        "Use ponto ou vírgula como decimal; não escreva unidades nas células.",
    ]})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, sheet_name="analises", index=False)
        instr.to_excel(w, sheet_name="instrucoes", index=False)
    return buf.getvalue()


def ler_excel(arquivo, nomes_talhoes: list[str]) -> tuple[dict[str, Analise], list[str]]:
    """Lê a planilha. Retorna ({nome do talhão ou FAZENDA: Analise}, avisos)."""
    df = pd.read_excel(arquivo, sheet_name=0, dtype=object)
    df.columns = [str(c).strip().lower() for c in df.columns]
    if "talhao" not in df.columns:
        return {}, ["A planilha precisa da coluna 'talhao'. Baixe o modelo no app."]
    por_nome = {n.strip().lower(): n for n in nomes_talhoes}
    out, avisos = {}, []
    for i, r in df.iterrows():
        nome = str(r.get("talhao") or "").strip()
        if not nome or nome.lower() == "nan":
            continue
        chave = FAZENDA if nome.upper() == "FAZENDA" else por_nome.get(nome.lower())
        if chave is None:
            avisos.append(f"Linha {i + 2}: talhão '{nome}' não está cadastrado na aba 2; linha ignorada.")
            continue
        a = Analise(origem="Excel")
        ext = str(r.get("extrator_p") or "").strip().lower()
        a.extrator_p = "resina" if ext.startswith("resina") else "mehlich"
        met = str(r.get("ph_metodo") or "").strip().lower()
        a.ph_metodo = "agua" if met.startswith(("agua", "água", "h2o", "h₂o")) else "cacl2"
        for col, campo in _MAPA_EXCEL.items():
            try:
                setattr(a, campo, _num(r.get(col)))
            except ValueError:
                avisos.append(f"Linha {i + 2} ({nome}): '{r.get(col)}' em {col} não é número.")
        out[chave] = a
    return out, avisos


# ------------------------------------------------------------------ PDF
_UNIDADES = [r"m?mol\s*c?\s*/?\s*dm\s*[3³]", r"c?mol\s*c", r"mg\s*/\s*dm\s*[3³]", r"g\s*/\s*kg", r"dag\s*/\s*kg",
             r"mg\s*dm-?\s*[3³]", r"dm\s*[3³]"]
_NUM = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)(?![\w])")


@dataclass
class LeituraPDF:
    analise: Analise
    encontrados: dict[str, str] = field(default_factory=dict)  # campo -> linha do PDF de onde veio
    texto: str = ""


def _primeiro_numero(linha_sem_unidade: str, depois_de: int) -> float | None:
    m = _NUM.search(linha_sem_unidade, depois_de)
    return float(m.group(1).replace(",", ".")) if m else None


def ler_texto_laudo(texto: str) -> LeituraPDF:
    """Procura, linha a linha, rótulos comuns de laudos de solo. Pega o primeiro número depois do rótulo.

    É uma leitura aproximada: cada laboratório tem um leiaute. O resultado deve ser conferido.
    """
    a = Analise(origem="PDF")
    achou: dict[str, str] = {}
    if re.search(r"resina", texto, re.I) and not re.search(r"mehlich", texto, re.I):
        a.extrator_p = "resina"
    rotulos = [
        ("argila", r"\bargila\b"),
        ("p", r"(?:^|\s)(?:p|f[óo]sforo)(?:\s*\((?:mehlich|resina|meh)[^)]*\))?(?=\s|$|:)"),
        ("k", r"(?:^|\s)(?:k|pot[áa]ssio)(?=\s|$|:|\()"),
        ("ca", r"(?:^|\s)(?:ca|c[áa]lcio)(?=\s|$|:|\()"),
        ("mg", r"(?:^|\s)(?:mg|magn[ée]sio)(?=\s|$|:|\()"),
        ("h_al", r"h\s*\+\s*al|acidez\s+potencial"),
        ("zn", r"(?:^|\s)(?:zn|zinco)(?=\s|$|:|\()"),
        ("b", r"(?:^\s*b(?=\s|$|:|\()|\bboro\b)"),
        ("cu", r"(?:^|\s)(?:cu|cobre)(?=\s|$|:|\()"),
        ("fe", r"(?:^|\s)(?:fe|ferro)(?=\s|$|:|\()"),
        ("mn", r"(?:^|\s)(?:mn|mangan[êe]s)(?=\s|$|:|\()"),
    ]
    for linha in texto.splitlines():
        bruta = linha.strip()
        low = bruta.lower()
        if re.search(r"\bsmp\b", low):
            continue  # índice SMP (tampão), não é o pH do solo
        if "ph" not in achou and re.search(r"(?:^|\s)ph(?=\s|$|:|\()", low) and "sat" not in low:
            met = "agua" if re.search(r"[áa]gua|h\s*2\s*o|h₂o", low) else ("cacl2" if re.search(r"cacl", low) else None)
            sem_met = re.sub(r"ca\s*cl\s*2|cacl₂|h\s*2\s*o|h₂o|0[,.]01\s*m(?:ol)?(?:/l)?", " ", low)
            mph = re.search(r"(?:^|\s)ph", sem_met)
            v = _primeiro_numero(sem_met, mph.end()) if mph else None
            if v is not None and 3 <= v <= 9:
                a.ph = v
                if met:
                    a.ph_metodo = met
                achou["ph"] = bruta
            continue
        if not low or re.search(r"\brem\b|remanescente|ca\s*/\s*mg|ca\s*\+\s*mg|mg\s*/\s*k|ca\s*/\s*k|sat", low):
            continue  # P remanescente, relações e saturações não são os teores procurados
        limpa = re.sub(r"mehlich\s*-?\s*1|\bm-1\b", " mehlich ", low)
        for u in _UNIDADES:
            limpa = re.sub(u, " ", limpa)
        for campo, padrao in rotulos:
            if campo in achou:
                continue
            m = re.search(padrao, limpa)
            if not m:
                continue
            v = _primeiro_numero(limpa, m.end())
            if v is None:
                continue
            if campo == "argila" and (re.search(r"g\s*/\s*kg", low) or v > 100):
                v = v / 10  # g/kg -> %
            if campo == "argila" and re.search(r"dag\s*/\s*kg", low):
                pass  # dag/kg = %
            if campo == "k" and re.search(r"cmol", low):
                v = v * 391
            elif campo == "k" and re.search(r"mmol", low):
                v = v * 39.1
            if campo in ("ca", "mg", "h_al") and re.search(r"mmol", low):
                v = v / 10
            setattr(a, campo, round(v, 3))
            achou[campo] = bruta
    return LeituraPDF(a, achou, texto)


def ler_pdf(arquivo) -> LeituraPDF:
    import pdfplumber  # importado aqui: só quem usa PDF precisa da biblioteca

    with pdfplumber.open(arquivo) as pdf:
        texto = "\n".join((pg.extract_text() or "") for pg in pdf.pages)
    if not texto.strip():
        raise ValueError("O PDF não tem texto (pode ser imagem escaneada). Digite os valores ou use o Excel.")
    return ler_texto_laudo(texto)
