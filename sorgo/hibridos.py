"""Catálogo de híbridos de sorgo granífero (data/catalogo_sorgo.xlsx).

Aba "Hibridos": uma linha por híbrido, cabeçalho na linha que começa com "Híbrido".
Colunas usadas: Híbrido, Ciclo, Florescimento mín/máx, Colheita mín/máx (dias), Posicionamento,
e "Extração X (kg/t ou g/t)" / "Exportação X (kg/t ou g/t)" por tonelada de grão.
Ciclo do app (janela de chuva) = Colheita mín (dias). Coeficiente em branco = padrão da Embrapa.

Aba "Epoca_Populacao_Lista": época de plantio x população por híbrido e região geoclimática,
lida do gráfico do catálogo (indicativa).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

ARQUIVO = Path(__file__).resolve().parent.parent / "data" / "catalogo_sorgo.xlsx"
MACROS = ["N", "P2O5", "K2O", "S", "Ca", "Mg"]          # kg/t
MICROS = ["B", "Cu", "Fe", "Mn", "Zn"]                  # g/t
MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

REGIOES = {
    "Subtropical": "SP (Sul), PR (Norte) e MS (Sul)",
    "Tropical Alta": "DF, GO (Alto), MG (Sul, Triângulo Alto, Alto Paranaíba e Noroeste)",
    "Tropical Baixa": "SP (Norte), MG (Triângulo Baixo) e GO (Baixo)",
    "Norte": "MT (BR 163, Vale Araguaia e Itiquira), PA (Sul) e RO",
    "MATOPIBAPA": "BA (Oeste), PI (Sul e Sudeste), TO (Centro e Norte), MA e PA",
}
ALTITUDE_TERRAS_ALTAS = 700  # m; o catálogo separa terras altas (>700 m) e baixas (<700 m)


@dataclass
class Hibrido:
    nome: str
    ciclo_dias: int
    empresa: str = ""
    fonte: str = ""
    ciclo_txt: str = ""
    florescimento: str = ""
    colheita: str = ""
    posicionamento: str = ""
    exportacao: dict[str, float] = field(default_factory=dict)  # só os informados; macros kg/t, micros g/t
    extracao: dict[str, float] = field(default_factory=dict)
    florescimento_dae: float | None = None  # média de mín e máx do catálogo (suposto em DAE)
    emissao_dae: float | None = None        # emissão da panícula, média de mín e máx (DAE)

    @property
    def rotulo(self) -> str:
        return f"{self.nome} ({self.ciclo_txt.lower()})" if self.ciclo_txt else self.nome


def _num(v) -> float | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    t = str(v).strip().replace(",", ".")
    if not t or t.lower() in ("nan", "n/a", "-", "—", "não informado"):
        return None
    return float(t)


def _intervalo(a, b, un="dias") -> str:
    a, b = _num(a), _num(b)
    if a is None:
        return ""
    return f"{a:g} {un}" if b is None or a == b else f"{a:g}–{b:g} {un}"


def _media(a, b) -> float | None:
    vals = [v for v in (_num(a), _num(b)) if v is not None]
    return sum(vals) / len(vals) if vals else None


def _tabela(arquivo: Path, aba: str) -> pd.DataFrame:
    bruto = pd.read_excel(arquivo, sheet_name=aba, header=None, dtype=object)
    lin = next(i for i, v in enumerate(bruto[0]) if str(v).strip() == "Híbrido")
    df = bruto.iloc[lin + 1:].copy()
    df.columns = [str(c).strip() for c in bruto.iloc[lin]]
    return df[df["Híbrido"].notna() & df["Híbrido"].astype(str).str.strip().ne("")]


def carregar(arquivo: Path | str = ARQUIVO) -> tuple[list[Hibrido], list[str]]:
    """Retorna (híbridos, avisos). Sem arquivo: lista vazia."""
    arquivo = Path(arquivo)
    if not arquivo.exists():
        return [], []
    try:
        df = _tabela(arquivo, "Hibridos")
    except (StopIteration, ValueError, KeyError):
        return [], ["Catálogo de híbridos sem a aba 'Hibridos' ou sem a linha de cabeçalho 'Híbrido'."]
    fonte = ""
    try:
        notas = pd.read_excel(arquivo, sheet_name="Notas_Catalogo", header=None, dtype=object)
        fonte = next((str(r[1]) for _, r in notas.iterrows() if str(r[0]).strip() == "Fonte"), "")
    except ValueError:
        pass
    out, avisos = [], []
    for _, r in df.iterrows():
        nome = str(r["Híbrido"]).strip()
        if nome.lower().startswith(("extração", "fonte", "obs")):
            continue
        ciclo = _num(r.get("Colheita mín (dias)"))
        if not ciclo:
            avisos.append(f"{nome}: sem 'Colheita mín (dias)'; híbrido ignorado.")
            continue
        exp, ext = {}, {}
        for col in df.columns:
            m = re.match(r"(Exportação|Extração) (\w+) \((kg|g)/t\)", col)
            if not m:
                continue
            v = _num(r.get(col))
            if v is not None:
                (exp if m.group(1) == "Exportação" else ext)[m.group(2)] = v
        out.append(Hibrido(
            nome, int(round(ciclo)), "", fonte, str(r.get("Ciclo") or "").strip(),
            _intervalo(r.get("Florescimento mín (dias)"), r.get("Florescimento máx (dias)")),
            _intervalo(r.get("Colheita mín (dias)"), r.get("Colheita máx (dias)")),
            str(r.get("Posicionamento / recomendação") or "").strip(), exp, ext,
            _media(r.get("Florescimento mín (dias)"), r.get("Florescimento máx (dias)")),
            _media(r.get("Emissão panícula mín (dias após emergência)"),
                   r.get("Emissão panícula máx (dias após emergência)"))))
        if not exp:
            avisos.append(f"{nome}: sem dados de extração e exportação no catálogo; o app usa o padrão da Embrapa.")
    return out, avisos


# ------------------------------------------------------------------ época x população
@dataclass
class Janela:
    classificacao: str          # Recomendado, Competitivo, Não recomendado, ou "fora da grade"
    populacao: str = ""         # como impresso, mil plantas/ha
    periodo: str = ""


def carregar_epocas(arquivo: Path | str = ARQUIVO) -> pd.DataFrame:
    arquivo = Path(arquivo)
    if not arquivo.exists():
        return pd.DataFrame()
    try:
        return pd.read_excel(arquivo, sheet_name="Epoca_Populacao_Lista", dtype=object)
    except ValueError:
        return pd.DataFrame()


def periodo_do_dia(d: date) -> str:
    """Mês dividido em 4 partes, como na grade do catálogo: dias 1–7, 8–15, 16–23, 24–fim (aprox.)."""
    parte = 1 if d.day <= 7 else 2 if d.day <= 15 else 3 if d.day <= 23 else 4
    return f"{MESES[d.month - 1]} {parte}/4"


def janela(epocas: pd.DataFrame, hibrido: str, regiao: str, plantio: date) -> Janela:
    per = periodo_do_dia(plantio)
    if epocas.empty:
        return Janela("fora da grade", "", per)
    sel = epocas[(epocas["Híbrido"] == hibrido) & (epocas["Região geoclimática"] == regiao)]
    if sel.empty:
        return Janela("sem indicação para esta região", "", per)
    lin = sel[sel["Período"] == per]
    if lin.empty:
        return Janela("fora da grade", "", per)
    r = lin.iloc[0]
    pop = r.get("População (como impresso)")
    return Janela(str(r["Classificação"]), "" if pd.isna(pop) else str(pop), per)


def regioes_do_hibrido(epocas: pd.DataFrame, hibrido: str) -> list[str]:
    if epocas.empty:
        return []
    return list(dict.fromkeys(epocas.loc[epocas["Híbrido"] == hibrido, "Região geoclimática"]))


def sugerir_regiao(uf: str, altitude: float | None) -> str | None:
    """Região geoclimática do catálogo pelo estado (e altitude, onde o catálogo separa alto/baixo).
    Retorna None quando o estado não é coberto ou é ambíguo (o usuário escolhe)."""
    if uf in ("BA", "PI", "TO", "MA"):
        return "MATOPIBAPA"
    if uf in ("MT", "RO"):
        return "Norte"
    if uf == "DF":
        return "Tropical Alta"
    if uf in ("GO", "MG") and altitude is not None:
        return "Tropical Alta" if altitude > ALTITUDE_TERRAS_ALTAS else "Tropical Baixa"
    if uf in ("PR", "MS"):
        return "Subtropical"
    return None  # SP (Sul ou Norte), PA (Sul ou MATOPIBAPA), GO/MG sem altitude, demais estados
