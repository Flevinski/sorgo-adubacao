"""Cálculo da recomendação de adubação do sorgo granífero.

Todas as tabelas e coeficientes estão neste arquivo, com a fonte ao lado.
Valores marcados como PREMISSA não são oficiais: são escolhas do sistema,
editáveis pelo usuário.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Coeficientes do sorgo — Coelho (2023), Embrapa Milho e Sorgo, Com. Téc. 258.
# Exportação pelos grãos (kg por t de grão). P e K convertidos para óxidos
# (P x 2,29 = P2O5; K x 1,20 = K2O).
EXPORTACAO = {"N": 17.92, "P2O5": 2.14 * 2.29, "K2O": 2.90 * 1.20, "S": 0.92}
# Extração total por t de grão: total da Tabela 2 dividido pela produtividade
# média do ensaio (6,53 t/ha). Usada só como referência.
EXTRACAO = {"N": 25.74, "P2O5": 2.80 * 2.29, "K2O": 14.42 * 1.20}

# Exportação de culturas antecessoras (kg/t de grão).
# Soja e milho P2O5: Embrapa Cerrados CT 33. K2O: Embrapa CT 142.
EXPORTACAO_ANTECESSORA = {
    "soja": {"P2O5": 15.0, "K2O": 20.0},
    "milho": {"P2O5": 5.0, "K2O": 3.7},
}

ESTADOS_CERRADO = {"GO", "DF", "MT", "MS", "TO", "BA", "MA", "PI"}
ESTADOS_SEM_TABELA = {"SP", "PR", "SC", "RS"}

NOMES = {
    "mb": "muito baixo", "b": "baixo", "m": "médio", "bom": "bom", "mbom": "muito bom",
    "ad": "adequado", "al": "alto", "mal": "muito alto", "sem": "sem análise (reposição)",
}

# CFSEMG via Embrapa Milho e Sorgo, Sistema de Produção 2 (9ª ed., 2015), Tabela 6.
# Faixas de produtividade: 0 = 4–6 t/ha, 1 = 6–8 t/ha. Colunas: baixo, médio, bom.
TAB_P2O5 = [(70, 50, 30), (80, 60, 40)]
TAB_K2O = [(50, 40, 20), (70, 60, 40)]
N_COBERTURA = [40, 80]
N_SEMEADURA_FAIXA = (20, 30)
N_SEMEADURA_CALCULO = 25  # PREMISSA: meio da faixa 20–30
REDUCAO_N_APOS_SOJA = 20
S_ANUAL = 30.0  # kg/ha de S por ano (Embrapa Milho e Sorgo)

# Embrapa Cerrados CT 33, Tabela 2: (argila máx %, NC Mehlich-1, CTP Mehlich-1, CTP resina).
# Nível crítico da resina = 15 mg/dm3 em todas as faixas.
CTP_CERRADO = [
    (15, 20, 5, 6), (20, 18, 6, 7), (25, 17, 7, 8), (30, 15, 9, 9),
    (35, 14, 11, 10), (40, 13, 15, 12), (45, 11, 18, 13), (50, 10, 23, 14),
    (55, 8, 29, 15), (60, 7, 37, 16), (65, 5, 54, 17), (70, 4, 70, 19),
]
NC_RESINA_CERRADO = 15


@dataclass
class Entrada:
    uf: str = "GO"
    sistema: str = "auto"  # auto | cerrado | mg
    epoca: str = "safrinha"
    argila: float = 45
    extrator_p: str = "mehlich"  # mehlich | resina
    p: float = 7
    k_mg_dm3: float = 55
    ca: float = 2.8
    mg: float = 0.9
    h_al: float = 4.2
    zn: float | None = 1.4
    ca_subsuperficie: float | None = 0.6  # None = sem análise de 20–40 cm
    m_subsuperficie: float | None = 15
    v_desejado: float = 60
    prnt: float = 85
    produtividade: float = 5.0
    p_corretivo: bool = False  # adubação corretiva de P (sistema Cerrado): só se o usuário escolher
    nc_cerrado_pct: int = 80  # 80 ou 90
    anos_correcao_p: int = 1
    antecessora: str = "soja"
    prod_antecessora: float = 3.8
    p2o5_antecessora: float = 90
    k2o_antecessora: float = 80
    exp_p2o5_antecessora: float | None = None
    exp_k2o_antecessora: float | None = None
    analise_depois_antecessora: bool = False
    aproveitamento_saldo: float = 0.5  # PREMISSA
    s_antecessora: float = 0.0  # kg/ha de S aplicados na antecessora no mesmo ano agrícola
    ajuste_n: float = 0
    sem_analise: bool = False
    # Fatores de correção pelo pH, escolhidos pelo usuário (1 = sem correção)
    fator_ph: dict = field(default_factory=dict)  # chaves N, P2O5, K2O, S  # sem análise de solo: só reposição de P e K, sem calagem
    # Coeficientes do híbrido (kg/t). Nutriente ausente = padrão Embrapa.
    exportacao: dict = field(default_factory=dict)
    extracao: dict = field(default_factory=dict)


@dataclass
class Resultado:
    sistema: str
    n_semeadura: float
    n_cobertura: float
    p2o5: float
    k2o: float
    k2o_semeadura: float
    k2o_cobertura: float
    classe_p: str
    classe_k: str
    calcario_t_ha: float | None  # None = sem análise
    v_atual: float | None
    ctc: float | None
    gesso_indicado: bool | None  # None = sem análise de 20–40 cm
    s_kg_ha: float
    zn_kg_ha: str
    credito_p: float
    credito_k: float
    saldo_p: float
    saldo_k: float
    memoria: list[str] = field(default_factory=list)
    alertas: list[str] = field(default_factory=list)
    coef_exportacao: dict = field(default_factory=dict)
    coef_extracao: dict = field(default_factory=dict)

    @property
    def n_total(self) -> float:
        return self.n_semeadura + self.n_cobertura


def classe_p_mg(argila: float, p: float, extrator: str) -> str:
    if extrator == "resina":
        return "b" if p <= 20 else "m" if p <= 40 else "bom"
    if argila >= 60:
        t = (2.8, 5.4, 8, 12)
    elif argila >= 35:
        t = (4.1, 8, 12, 18)
    elif argila >= 15:
        t = (6.7, 12, 20, 30)
    else:
        t = (10.1, 20, 30, 45)
    if p < t[0]:
        return "mb"
    if p <= t[1]:
        return "b"
    if p <= t[2]:
        return "m"
    if p <= t[3]:
        return "bom"
    return "mbom"


def classe_k_mg(k: float) -> str:
    if k < 16:
        return "mb"
    if k <= 40:
        return "b"
    if k <= 70:
        return "m"
    if k <= 120:
        return "bom"
    return "mbom"


def classe_p_cerrado(argila: float, p: float, extrator: str) -> str:
    if extrator == "resina":
        t = (5, 8, 14, 20, 35)
    elif argila <= 15:
        t = (6, 12, 18, 25, 40)
    elif argila <= 35:
        t = (5, 10, 15, 20, 35)
    elif argila <= 60:
        t = (3, 5, 8, 12, 18)
    else:
        t = (2, 3, 4, 6, 9)
    for lim, c in zip(t, ("mb", "b", "m", "ad", "al")):
        if p <= lim:
            return c
    return "mal"


def linha_ctp(argila: float) -> tuple:
    for linha in CTP_CERRADO:
        if argila <= linha[0]:
            return linha
    return CTP_CERRADO[-1]


def sistema_para(uf: str, escolha: str = "auto") -> str:
    if escolha in ("cerrado", "mg"):
        return escolha
    return "cerrado" if uf in ESTADOS_CERRADO else "mg"


def recomendar(e: Entrada) -> Resultado:
    mem: list[str] = []
    al: list[str] = []
    sis = sistema_para(e.uf, e.sistema)
    y = e.produtividade
    if y <= 0:
        raise ValueError("Informe a produtividade esperada (t/ha).")
    faixa = 0 if y < 6 else 1
    exp_sorgo = {**EXPORTACAO, **e.exportacao}
    ext_sorgo = {**EXTRACAO, **e.extracao}
    if e.exportacao:
        mem.append("Exportação do híbrido usada: " + ", ".join(f"{k} {v:g} kg/t" for k, v in e.exportacao.items())
                   + ". Demais nutrientes: padrão Embrapa.")

    if e.uf in ESTADOS_SEM_TABELA or e.uf not in ESTADOS_CERRADO | {"MG"}:
        al.append(f"{e.uf} tem tabela oficial própria que não está implementada. "
                  "O resultado usa a CFSEMG só como referência.")
    if y < 4:
        al.append("A tabela da CFSEMG começa em 4 t/ha (67 sc/ha); abaixo disso usei a faixa de 4–6 t/ha (67–100 sc/ha).")
    if y > 8:
        al.append("A tabela da CFSEMG vai até 8 t/ha (133 sc/ha); acima disso usei a faixa de 6–8 t/ha (100–133 sc/ha). "
                  "Compare com o balanço de exportação.")

    # --- saldo e crédito da antecessora -----------------------------------
    ref = EXPORTACAO_ANTECESSORA.get(e.antecessora, {})
    exp_p = e.exp_p2o5_antecessora if e.exp_p2o5_antecessora is not None else ref.get("P2O5")
    exp_k = e.exp_k2o_antecessora if e.exp_k2o_antecessora is not None else ref.get("K2O")
    if (exp_p is None or exp_k is None) and (e.p2o5_antecessora or e.k2o_antecessora) \
            and e.antecessora != "pousio":
        al.append("Sem coeficiente de exportação da antecessora: informe os kg/t de P₂O₅ e K₂O "
                  "para o saldo ser calculado.")
    exp_p = exp_p or 0.0
    exp_k = exp_k or 0.0
    saldo_p = e.p2o5_antecessora - e.prod_antecessora * exp_p
    saldo_k = e.k2o_antecessora - e.prod_antecessora * exp_k
    cred_p = cred_k = 0.0
    if e.analise_depois_antecessora:
        mem.append("Análise feita depois da antecessora: o residual já está no laudo, sem crédito extra.")
    else:
        cred_p = max(0.0, saldo_p) * e.aproveitamento_saldo
        cred_k = max(0.0, saldo_k) * e.aproveitamento_saldo
        mem.append(f"Saldo da antecessora: P₂O₅ {saldo_p:.0f}, K₂O {saldo_k:.0f} kg/ha. "
                   f"Crédito ({e.aproveitamento_saldo:.0%} do saldo positivo, premissa): "
                   f"P₂O₅ {cred_p:.0f}, K₂O {cred_k:.0f}.")
    neg = [n for n, s in (("P", saldo_p), ("K", saldo_k)) if s < 0]
    if neg:
        al.append(f"A antecessora exportou mais do que recebeu em {' e '.join(neg)}. "
                  "Se a análise é de antes dela, o solo hoje deve estar abaixo do laudo.")

    # --- fósforo -----------------------------------------------------------
    if e.sem_analise:
        cp = "sem"
        if sis == "cerrado":  # manutenção = exportação (taxa de desfrute 100%, Embrapa CT 33)
            p_base = y * exp_sorgo["P2O5"]
            mem.append(f"P sem análise: reposição da exportação, {y:.1f} t × {exp_sorgo['P2O5']:.1f} kg P₂O₅/t "
                       f"= {p_base:.0f} kg/ha.")
        else:  # CFSEMG: reposição de 8–10 kg P2O5 por t de grão
            p_base = y * 9
            mem.append(f"P sem análise: reposição, {y:.1f} t × 9 kg P₂O₅/t (faixa 8–10) = {p_base:.0f} kg/ha.")
        al.append("Sem análise de solo: P e K só repõem o que os grãos exportam. Isso supõe solo já corrigido "
                  "(teores médios ou acima); em solo pobre a dose fica baixa. Calagem, gesso e micronutrientes "
                  "não são avaliados. O ideal é fazer a análise.")
    elif sis == "cerrado":
        cp = classe_p_cerrado(e.argila, e.p, e.extrator_p)
        lin = linha_ctp(e.argila)
        if e.argila < 10 or e.argila > 70:
            al.append("Argila fora de 10–70%: usei a linha mais próxima da tabela de capacidade tampão.")
        fat = 1.4 if e.nc_cerrado_pct == 90 else 1.0
        nc = (NC_RESINA_CERRADO if e.extrator_p == "resina" else lin[1]) * fat
        ctp = lin[3] if e.extrator_p == "resina" else lin[2]
        falta_p = max(0.0, nc - e.p) * ctp if cp in ("mb", "b", "m") else 0.0
        corr = falta_p if e.p_corretivo else 0.0
        anos = max(1, int(round(e.anos_correcao_p)))
        fm = {"al": 2 / 3, "mal": 0.0}.get(cp, 1.0)
        man = y * exp_sorgo["P2O5"]
        p_base = corr / anos + man * fm
        txt_corr = (f"Corretiva = ({nc:.1f} − {e.p:.1f}) × CTP {ctp} = {corr:.0f} kg/ha"
                    f"{f' em {anos} anos' if anos > 1 else ''}. ") if e.p_corretivo else \
            "Corretiva não usada (opção do usuário). "
        mem.append(f"P classe {NOMES[cp]} (Cerrado). {txt_corr}"
                   f"Manutenção = {y:.1f} t × {exp_sorgo['P2O5']:.1f} kg/t × {fm:.0%} = {man * fm:.0f}.")
        if falta_p and not e.p_corretivo:
            al.append(f"P {NOMES[cp]} no sistema Cerrado e adubação corretiva desligada: a dose é só manutenção. "
                      f"A correção completa seria de cerca de {falta_p:.0f} kg/ha de P₂O₅ (aba 7).")
        if cp == "mal":
            al.append("P muito alto: a manutenção pode ser suspensa por um ano ou mais (Embrapa CT 33).")
    else:
        cp = classe_p_mg(e.argila, e.p, e.extrator_p)
        if cp == "mbom":
            p_base = y * 9
            mem.append(f"P muito bom: só reposição, {y:.1f} t × 9 kg P₂O₅/t (faixa 8–10).")
        else:
            i = {"m": 1, "bom": 2}.get(cp, 0)
            p_base = TAB_P2O5[faixa][i]
            mem.append(f"P classe {NOMES[cp]} (CFSEMG), faixa {'6–8 t/ha (100–133 sc/ha)' if faixa else '4–6 t/ha (67–100 sc/ha)'}: {p_base} kg/ha.")
            if cp == "mb":
                al.append("A tabela não tem coluna 'muito baixo'; usei a de 'baixo'. Considere correção.")
    p2o5 = max(0.0, p_base - cred_p)
    fp = e.fator_ph.get("P2O5", 1.0)
    if fp != 1.0:
        mem.append(f"P₂O₅ × {fp:g} (correção pelo pH escolhida pelo usuário): {p2o5:.0f} → {p2o5 * fp:.0f} kg/ha.")
        p2o5 *= fp

    # --- potássio ------------------------------------------------------------
    ck = "sem" if e.sem_analise else classe_k_mg(e.k_mg_dm3)
    if ck in ("mbom", "sem"):
        c = 4 if y <= 6 else 6 if y >= 8 else 5
        k_base = y * c
        mem.append(f"K {'sem análise' if ck == 'sem' else 'muito bom'}: reposição {y:.1f} t × {c} kg K₂O/t"
                   f"{' (5 é interpolado entre 4 e 6)' if c == 5 else ''}.")
    else:
        i = {"m": 1, "bom": 2}.get(ck, 0)
        k_base = TAB_K2O[faixa][i]
        mem.append(f"K classe {NOMES[ck]} (CFSEMG), {e.k_mg_dm3:.0f} mg/dm³: {k_base} kg/ha.")
    k2o = max(0.0, k_base - cred_k)
    fk = e.fator_ph.get("K2O", 1.0)
    if fk != 1.0:
        mem.append(f"K₂O × {fk:g} (correção pelo pH escolhida pelo usuário): {k2o:.0f} → {k2o * fk:.0f} kg/ha.")
        k2o *= fk
    parcelar = k2o > 80 or (e.argila is not None and e.argila < 15)
    k_sem = k2o / 2 if parcelar else k2o
    k_cob = k2o / 2 if parcelar else 0.0
    if parcelar:
        mem.append("K parcelado: dose acima de 80 kg/ha ou solo arenoso.")

    # --- nitrogênio ----------------------------------------------------------
    n_base = N_COBERTURA[faixa]
    red = REDUCAO_N_APOS_SOJA if e.antecessora == "soja" else 0
    n_cob = max(0.0, n_base - red + e.ajuste_n)
    fn = e.fator_ph.get("N", 1.0)
    if fn != 1.0:
        mem.append(f"N em cobertura × {fn:g} (correção pelo pH escolhida pelo usuário): {n_cob:.0f} → "
                   f"{n_cob * fn:.0f} kg/ha. A referência de N na semeadura também é multiplicada.")
        n_cob *= fn
    if e.antecessora not in ("soja", "pousio", "nenhuma"):
        al.append("Não há ajuste oficial de N para esta antecessora (só para soja: −20 kg/ha). "
                  "Use o ajuste manual se tiver base local.")
    mem.append(f"N: semeadura 20–30 kg/ha; cobertura {n_base}{' − 20 após soja' if red else ''}"
               f"{f' {e.ajuste_n:+.0f} ajuste manual' if e.ajuste_n else ''} = {n_cob:.0f} kg/ha, "
               "com plantas de 30–40 cm; ureia incorporada a ~5 cm.")

    # --- calagem, gesso, S, Zn -------------------------------------------
    if e.sem_analise:
        ctc = v1 = nc_cal = None
    else:
        k_cmol = e.k_mg_dm3 / 391
        sb = e.ca + e.mg + k_cmol
        ctc = sb + e.h_al
        v1 = 100 * sb / ctc if ctc else 0.0
        nc_cal = max(0.0, ctc * (e.v_desejado - v1) / (e.prnt or 100))
    if e.ca_subsuperficie is None and e.m_subsuperficie is None:
        gesso = None
    else:
        gesso = (e.ca_subsuperficie is not None and e.ca_subsuperficie < 0.5) or \
                (e.m_subsuperficie is not None and e.m_subsuperficie > 25)
    s = max(0.0, S_ANUAL - e.s_antecessora) * e.fator_ph.get("S", 1.0)
    if e.s_antecessora:
        mem.append(f"S: {S_ANUAL:.0f} kg/ha por ano − {e.s_antecessora:g} aplicados na antecessora = {s:.0f} kg/ha "
                   "(premissa: a antecessora é do mesmo ano agrícola).")
    zn = "sem dado" if e.zn is None else ("1 a 2" if e.zn < 1 else "0")

    if e.epoca == "safrinha":
        al.append("Safrinha: a produtividade depende das últimas chuvas e do residual da safra de verão.")

    return Resultado(
        sistema=sis, n_semeadura=N_SEMEADURA_CALCULO * fn, n_cobertura=n_cob,
        p2o5=p2o5, k2o=k2o, k2o_semeadura=k_sem, k2o_cobertura=k_cob,
        classe_p=NOMES[cp], classe_k=NOMES[ck], calcario_t_ha=nc_cal, v_atual=v1, ctc=ctc,
        gesso_indicado=gesso, s_kg_ha=s, zn_kg_ha=zn, credito_p=cred_p, credito_k=cred_k,
        saldo_p=saldo_p, saldo_k=saldo_k, memoria=mem, alertas=al,
        coef_exportacao=exp_sorgo, coef_extracao=ext_sorgo,
    )


def parse_formulado(texto: str) -> tuple[float, float, float] | None:
    partes = [p for p in texto.replace(",", ".").replace(" ", "-").split("-") if p]
    try:
        n, p, k = (float(x) for x in partes[:3])
    except ValueError:
        return None
    if len(partes) < 3 or p <= 0:
        return None
    return n, p, k


def produtos(r: Resultado, modo: str, formulado: str = "08-28-16", fonte_p: float = 52,
             fonte_n: float = 45, kcl: float = 60) -> tuple[list[tuple[str, str, float]], float, list[str]]:
    """Converte nutrientes em produtos. Retorna (linhas, N real na semeadura, alertas)."""
    linhas: list[tuple[str, str, float]] = []
    al: list[str] = []
    nome_n = "Ureia" if fonte_n == 45 else "Sulfato de amônio"
    n_sem = float(r.n_semeadura)
    if modo == "formulado":
        g = parse_formulado(formulado)
        if not g:
            al.append("Formulado inválido: use o formato N-P-K, ex. 08-28-16.")
        else:
            q = r.p2o5 / (g[1] / 100) if r.p2o5 > 0 else (r.k2o_semeadura / (g[2] / 100) if g[2] else 0)
            n_sem = q * g[0] / 100
            k_f = q * g[2] / 100
            linhas.append(("Semeadura", formulado, q))
            comp = r.k2o_semeadura - k_f
            if comp > 1:
                linhas.append(("Semeadura (complemento K)", "KCl", comp / (kcl / 100)))
            elif comp < -10:
                al.append(f"O formulado entrega {k_f:.0f} kg/ha de K₂O, {-comp:.0f} acima do recomendado na semeadura.")
            if q > 0 and n_sem < 20:
                al.append(f"O formulado entrega {n_sem:.0f} kg/ha de N na semeadura; a referência é 20–30.")
    else:
        nome_p = {52: "MAP", 46: "Superfosfato triplo", 18: "Superfosfato simples"}.get(fonte_p, "Fonte de P")
        q = r.p2o5 / (fonte_p / 100)
        linhas.append(("Semeadura", nome_p, q))
        if fonte_p == 52:
            n_sem = q * 0.11
        else:
            linhas.append(("Semeadura (N)", nome_n, r.n_semeadura / (fonte_n / 100)))
        if r.k2o_semeadura > 0:
            linhas.append(("Semeadura", "KCl", r.k2o_semeadura / (kcl / 100)))
    if r.n_cobertura > 0:
        linhas.append(("Cobertura (plantas com 30–40 cm)", nome_n, r.n_cobertura / (fonte_n / 100)))
    if r.k2o_cobertura > 0:
        linhas.append(("Cobertura, junto com o N", "KCl", r.k2o_cobertura / (kcl / 100)))
    return linhas, n_sem, al
