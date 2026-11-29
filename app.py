"""Recomendação de adubação para sorgo granífero — app Streamlit."""
from __future__ import annotations

from datetime import date

import pandas as pd
import requests
import streamlit as st

from sorgo import ana, chuva, coordenadas, hibridos, municipios
from sorgo.recomendacao import (EXPORTACAO_ANTECESSORA, Entrada,
                                produtos, recomendar, sistema_para)

st.set_page_config(page_title="Adubação do sorgo granífero", page_icon="🌾", layout="wide")

UFS = ["AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB",
       "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"]
KG_SACA = 60  # saca padrão de grãos
OUTRO = "__outro__"
MAX_ESTACOES = 10  # quantas estações próximas testar no modo automático
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
ANTECESSORAS = {"soja": "Soja", "milho": "Milho", "feijao": "Feijão", "algodao": "Algodão",
                "pasto": "Pastagem / braquiária", "pousio": "Pousio", "outra": "Outra"}


@st.cache_data
def lista_municipios():
    return municipios.carregar()


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def serie_nasa(lat: float, lon: float, ini: date, fim: date):
    # Cache por coordenada e período: evita repetir a mesma consulta na NASA POWER.
    return chuva.baixar_nasa(lat, lon, ini, fim)


@st.cache_data
def catalogo_hibridos():
    return hibridos.carregar()


@st.cache_data(ttl=30 * 24 * 3600, show_spinner=False)
def inventario_ana(uf: str):
    return ana.baixar_inventario(uf)


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def serie_ana(codigo: str, ini: date, fim: date):
    return ana.baixar_serie(codigo, ini, fim)


def estacoes_proximas(uf: str, lat: float, lon: float, ano: int, anos: int):
    """Estações da ANA no raio; inclui estados vizinhos quando há poucas no próprio estado."""
    lista = list(inventario_ana(uf))
    cand = ana.candidatas(lista, lat, lon, ano, anos)
    if len(cand) < 3:
        for v in ana.VIZINHOS.get(uf, []):
            try:
                lista += inventario_ana(v)
            except requests.RequestException:
                continue
        cand = ana.candidatas(lista, lat, lon, ano, anos)
    return cand


def proximo_20_fev(hoje: date) -> date:
    d = date(hoje.year, 2, 20)
    return d if d >= hoje else date(hoje.year + 1, 2, 20)


st.title("Recomendação de adubação — sorgo granífero")
st.caption("N, P₂O₅ e K₂O a partir do local, da análise de solo, da meta de produtividade, da cultura "
           "anterior e da chuva histórica do município. Os valores iniciais são um exemplo. "
           "Ferramenta de apoio: a recomendação final é do engenheiro-agrônomo responsável.")

abas = st.tabs(["1. Identificação e meta", "2. Chuva", "3. Análise de solo", "4. Fósforo e antecessora",
                "5. Fertilizantes", "6. Recomendação"])
t1, t_chuva, t2, t3, t4, t_rec = abas

with t1:
    c1, c2 = st.columns(2)
    produtor = c1.text_input("Nome do produtor")
    fazenda = c2.text_input("Nome da fazenda")
    c1, c2 = st.columns(2)
    gps_lat_txt = c1.text_input("Latitude da fazenda (GPS)", placeholder="-17.7923 ou 17°47'32\"S")
    gps_lon_txt = c2.text_input("Longitude da fazenda (GPS)", placeholder="-50.9192 ou 50°55'09\"O")
    gps, erro_gps = None, ""
    if gps_lat_txt.strip() or gps_lon_txt.strip():
        try:
            gps = (coordenadas.ler(gps_lat_txt, "lat"), coordenadas.ler(gps_lon_txt, "lon"))
        except ValueError as ex:
            erro_gps = f"Coordenada GPS inválida ({ex}). Use graus decimais (-17.7923) ou graus/minutos/segundos (17°47'32\"S)."
            st.error(erro_gps)
    st.caption("Opcional. Com o GPS, a chuva é buscada para a fazenda; sem ele, para a sede do município.")
    c_mun, c_uf = st.columns(2)
    uf = c_uf.selectbox("Estado", UFS, index=UFS.index("GO"))  # vem antes: a lista de municípios depende dele
    muns = municipios.por_uf(lista_municipios(), uf)
    nomes = [m["municipio"] for m in muns]
    mun_nome = c_mun.selectbox("Município", nomes, index=nomes.index("Rio Verde") if "Rio Verde" in nomes else 0)
    mun = muns[nomes.index(mun_nome)]
    if gps:
        dist_sede = ana.distancia_km(gps[0], gps[1], mun["lat"], mun["lon"])
        if dist_sede > 80:
            st.warning(f"O ponto GPS está a {dist_sede:.0f} km da sede de {mun_nome}. Confira as coordenadas e o município.")
    c1, c2 = st.columns(2)
    epoca = c1.selectbox("Época", ["safrinha", "safra"], format_func=lambda x: "2ª safra (safrinha)" if x == "safrinha" else "Safra de verão")
    prod_sc = c2.number_input("Produtividade esperada (sc/ha)", 10.0, 250.0, 83.0, 1.0, format="%.0f",
                              help=f"Saca de {KG_SACA} kg. Define a faixa da tabela de adubação e a reposição "
                                   "do que os grãos exportam.")
    prod = prod_sc * KG_SACA / 1000  # t/ha, unidade usada nas tabelas
    c2.caption(f"= {prod:.2f} t/ha".replace(".", ","))
    c1, c2 = st.columns(2)
    sis_escolha = c1.selectbox("Sistema de interpretação", ["auto", "cerrado", "mg"],
                               format_func={"auto": "Automático pelo estado", "cerrado": "Cerrado (Embrapa)", "mg": "Minas Gerais (CFSEMG)"}.get)
    plantio = c2.date_input("Data do plantio", proximo_20_fev(date.today()), format="DD/MM/YYYY")
    st.caption("Cerrado: P pela Embrapa Cerrados; K e N pela CFSEMG." if sistema_para(uf, sis_escolha) == "cerrado"
               else "CFSEMG (Minas Gerais), via Embrapa Milho e Sorgo.")
    cat_hib, avisos_hib = catalogo_hibridos()
    por_nome = {h.nome: h for h in cat_hib}
    c1, c2 = st.columns(2)
    hib_sel = c1.selectbox("Híbrido utilizado", [*por_nome, OUTRO],
                           format_func=lambda n: por_nome[n].rotulo if n in por_nome else
                           ("Não cadastrado (informar)" if cat_hib else "Catálogo vazio — informar o híbrido"))
    hib = por_nome.get(hib_sel)
    if hib:
        hib_nome = hib.nome
        ciclo = hib.ciclo_dias
        c2.text_input("Ciclo (dias, do catálogo)", f"{ciclo}", disabled=True,
                      help="Da semeadura à maturação fisiológica, conforme data/hibridos.xlsx.")
        c1, c2 = st.columns(2)
        anos = int(c1.number_input("Anos de histórico", 3, 45, 20))
    else:
        hib_nome = c2.text_input("Nome do híbrido")
        c1, c2 = st.columns(2)
        ciclo = int(c1.number_input("Ciclo (dias)", 60, 200, 115,
                                    help="Híbrido fora do catálogo: informe o ciclo da empresa de sementes."))
        anos = int(c2.number_input("Anos de histórico", 3, 45, 20))
    if hib:
        coef = [f"{k} {v:g}" for k, v in hib.exportacao.items()]
        st.caption(f"Ciclo de {ciclo} dias. " + (f"Exportação do híbrido (kg/t): {', '.join(coef)}. " if coef else
                   "Sem coeficientes próprios no catálogo: nutrientes pelo padrão da Embrapa. ")
                   + (f"Fonte: {hib.fonte}." if hib.fonte else ""))
    for a in avisos_hib:
        st.warning(a)
    st.caption("Próximos passos: chuva (aba 2), análise de solo (3), fósforo e antecessora (4) e fertilizantes (5). "
               "A recomendação sai na aba 6.")
with t_chuva:
    if gps:
        lat, lon = gps
        st.caption(f"Ponto usado: {lat:.5f}, {lon:.5f} — GPS da fazenda (aba 1).")
    else:
        with st.expander(f"Ponto usado: {mun['lat']:.4f}, {mun['lon']:.4f} (sede do município) — ajustar"):
            ca, cb = st.columns(2)
            lat = ca.number_input("Latitude", value=mun["lat"], format="%.4f", key=f"lat_{mun['codigo_ibge']}")
            lon = cb.number_input("Longitude", value=mun["lon"], format="%.4f", key=f"lon_{mun['codigo_ibge']}")
            st.caption("Para usar a localização da fazenda, preencha o GPS na aba 1.")
    fonte = st.radio("Fonte da chuva", ["ana", "nasa", "csv"], horizontal=True,
                     format_func={"ana": "Estação da ANA (recomendado)", "nasa": "NASA POWER (satélite)",
                                  "csv": "Meu pluviômetro (CSV)"}.get)
    arq, est_escolhida, cand_ana, erro_inv = None, None, [], ""
    if fonte == "ana":
        try:
            with st.spinner("Buscando estações da ANA próximas…"):
                cand_ana = estacoes_proximas(uf, lat, lon, plantio.year, anos)
        except requests.RequestException as ex:
            erro_inv = f"Não consegui acessar a ANA agora ({ex.__class__.__name__})."
        if cand_ana:
            opcoes = ["auto"] + [e.codigo for e in cand_ana[:10]]
            rot = {e.codigo: f"{e.nome.title()} ({e.codigo}, {e.responsavel}) — {e.distancia_km:.0f} km, {e.periodo}"
                   for e in cand_ana}
            est_escolhida = st.selectbox("Estação", opcoes,
                                         format_func=lambda c: "Automático: a mais próxima com histórico suficiente"
                                         if c == "auto" else rot[c])
        elif not erro_inv:
            erro_inv = "Nenhuma estação pluviométrica da ANA com histórico a até 60 km."
    elif fonte == "csv":
        arq = st.file_uploader("CSV com coluna de data e coluna de chuva (mm)", type=["csv", "txt"])

with t2:
    c1, c2, c3 = st.columns(3)
    argila = c1.number_input("Argila (%)", 0.0, 100.0, 45.0, 1.0)
    extrator = c2.selectbox("Extrator de P", ["mehlich", "resina"], format_func={"mehlich": "Mehlich-1", "resina": "Resina"}.get)
    p = c3.number_input("P (mg/dm³)", 0.0, 500.0, 7.0, 0.1)
    c1, c2, c3 = st.columns(3)
    k_val = c1.number_input("K", 0.0, 2000.0, 55.0, 1.0)
    k_un = c2.selectbox("Unidade de K", ["mg/dm³", "cmolc/dm³", "mmolc/dm³"])
    k_mg = k_val * {"mg/dm³": 1, "cmolc/dm³": 391, "mmolc/dm³": 39.1}[k_un]
    zn = c3.number_input("Zn (mg/dm³, Mehlich-1)", 0.0, 100.0, 1.4, 0.1)
    c1, c2, c3 = st.columns(3)
    ca_ = c1.number_input("Ca (cmolc/dm³)", 0.0, 30.0, 2.8, 0.1)
    mg_ = c2.number_input("Mg (cmolc/dm³)", 0.0, 30.0, 0.9, 0.1)
    hal = c3.number_input("H+Al (cmolc/dm³)", 0.0, 30.0, 4.2, 0.1)
    st.markdown("**Subsuperfície (20–40 cm) e calagem**")
    c1, c2, c3, c4 = st.columns(4)
    ca2 = c1.number_input("Ca 20–40 (cmolc/dm³)", 0.0, 30.0, 0.6, 0.1)
    m2 = c2.number_input("m% 20–40", 0.0, 100.0, 15.0, 1.0)
    v2 = c3.number_input("V% desejado", 0.0, 100.0, 60.0, 1.0, help="Cerrado: 50–60% (Embrapa).")
    prnt = c4.number_input("PRNT (%)", 1.0, 150.0, 85.0, 1.0)

with t3:
    c2, c3 = st.columns(2)
    nc_pct = c2.selectbox("P corretivo (Cerrado): nível crítico", [80, 90], format_func=lambda x: f"{x}% do potencial")
    anos_corr = int(c3.number_input("P corretivo: aplicar em (anos)", 1, 10, 1))
    st.markdown("**Cultura antecessora**")
    c1, c2, c3, c4 = st.columns(4)
    ant = c1.selectbox("Cultura", list(ANTECESSORAS), format_func=ANTECESSORAS.get)
    ya = c2.number_input("Produtividade (t/ha)", 0.0, 20.0, 3.8, 0.1)
    pa = c3.number_input("P₂O₅ aplicado (kg/ha)", 0.0, 500.0, 90.0, 5.0)
    ka = c4.number_input("K₂O aplicado (kg/ha)", 0.0, 500.0, 80.0, 5.0)
    ref = EXPORTACAO_ANTECESSORA.get(ant)
    c1, c2, c3 = st.columns(3)
    epa = c1.number_input("Exportação P₂O₅ (kg/t)", 0.0, 100.0, float(ref["P2O5"]) if ref else 0.0, 0.1,
                          key=f"epa_{ant}", help="Padrão: Embrapa (soja e milho). Para outras, informe.")
    eka = c2.number_input("Exportação K₂O (kg/t)", 0.0, 100.0, float(ref["K2O"]) if ref else 0.0, 0.1, key=f"eka_{ant}")
    depois = c3.selectbox("Análise de solo feita", [False, True],
                          format_func=lambda x: "Depois da colheita da antecessora" if x else "Antes da antecessora")
    c1, c2, c3 = st.columns(3)
    apr = c1.number_input("Aproveitamento do saldo (%)", 0, 100, 50, 5, help="Premissa, não é valor oficial.")
    s_ant = c2.selectbox("Antecessora recebeu S neste ano?", [False, True], format_func=lambda x: "Sim" if x else "Não")
    n_adj = c3.number_input("Ajuste manual de N (kg/ha, ±)", -100.0, 100.0, 0.0, 5.0)

with t4:
    c1, c2 = st.columns(2)
    modo = c1.radio("Modo", ["formulado", "simples"], format_func={"formulado": "Formulado NPK + complementos", "simples": "Fontes simples"}.get)
    formulado = c2.text_input("Formulado (N-P₂O₅-K₂O)", "08-28-16")
    c1, c2, c3 = st.columns(3)
    fonte_p = c1.selectbox("Fonte de P (simples)", [52, 46, 18], format_func={52: "MAP (11-52)", 46: "Superfosfato triplo (46%)", 18: "Superfosfato simples (18%)"}.get)
    fonte_n = c2.selectbox("Fonte de N em cobertura", [45, 20], format_func={45: "Ureia (45% N)", 20: "Sulfato de amônio (20% N)"}.get)
    kcl = c3.number_input("KCl (% K₂O)", 1.0, 100.0, 60.0, 1.0)
    st.caption("Garantias padrão de mercado; confira a do seu produto.")

# --------------------------------------------------------------------- cálculos
e = Entrada(uf=uf, sistema=sis_escolha, epoca=epoca, argila=argila, extrator_p=extrator, p=p, k_mg_dm3=k_mg,
            ca=ca_, mg=mg_, h_al=hal, zn=zn, ca_subsuperficie=ca2, m_subsuperficie=m2, v_desejado=v2, prnt=prnt,
            produtividade=prod, nc_cerrado_pct=nc_pct, anos_correcao_p=anos_corr, antecessora=ant,
            prod_antecessora=ya, p2o5_antecessora=pa, k2o_antecessora=ka,
            exp_p2o5_antecessora=epa if (ref or epa) else None, exp_k2o_antecessora=eka if (ref or eka) else None,
            analise_depois_antecessora=depois, aproveitamento_saldo=apr / 100, s_aplicado_antecessora=s_ant, ajuste_n=n_adj,
            exportacao=hib.exportacao if hib else {}, extracao=hib.extracao if hib else {})
r = recomendar(e)
linhas, n_sem, alertas_prod = produtos(r, modo, formulado, fonte_p, fonte_n, kcl)

# chuva
est, est_nasa, fonte_chuva, erro_chuva, avaliadas = None, None, "", "", []
fonte_reserva = False
ini, fim = chuva.periodo_download(plantio, ciclo, anos)
try:
    if fonte == "csv":
        if arq is None:
            raise ValueError("Envie o CSV do pluviômetro no item 1.")
        est = chuva.estatisticas(chuva.ler_csv(arq.getvalue().decode("utf-8", errors="replace")), plantio, ciclo)
        fonte_chuva = f"arquivo {arq.name}"
    elif fonte == "ana" and erro_inv:
        fonte_reserva = True  # ANA fora do ar: cai para a NASA, com aviso
    elif fonte == "ana":
        testar = cand_ana[:MAX_ESTACOES] if est_escolhida == "auto" else [e for e in cand_ana if e.codigo == est_escolhida]
        meta_anos = max(5, round(0.7 * anos))
        with st.spinner("Baixando séries das estações na ANA…"):
            for e in testar:
                try:
                    s_e = chuva.estatisticas(serie_ana(e.codigo, ini, fim), plantio, ciclo)
                except ValueError:
                    s_e = None
                avaliadas.append((e, s_e))
                if s_e and len(s_e.totais) >= meta_anos:
                    break  # a mais próxima com histórico suficiente
        validas = [(e, s) for e, s in avaliadas if s]
        if not validas:
            raise ValueError(f"Nenhuma das {len(avaliadas)} estação(ões) da ANA testada(s) tem ao menos 3 anos completos "
                             "na janela do ciclo. Escolha outra estação ou use a NASA.")
        e_ok, est = max(validas, key=lambda t: (len(t[1].totais), -t[0].distancia_km))
        fonte_chuva = (f"ANA, estação {e_ok.nome.title()} ({e_ok.codigo}, {e_ok.responsavel}), "
                       f"a {e_ok.distancia_km:.0f} km {'da fazenda' if gps else 'da sede'}")
    if fonte in ("ana", "nasa"):
        try:
            with st.spinner("Buscando chuva diária na NASA POWER…"):
                est_nasa = chuva.estatisticas(serie_nasa(round(lat, 4), round(lon, 4), ini, fim), plantio, ciclo)
        except (requests.RequestException, ValueError):
            est_nasa = None
        if fonte == "nasa" or fonte_reserva:
            if est_nasa is None:
                raise ValueError("Não consegui obter a chuva da NASA POWER agora. Tente de novo ou use outra fonte.")
            est, fonte_chuva = est_nasa, "NASA POWER (PRECTOTCORR, grade de satélite/reanálise)"
            if fonte_reserva:
                fonte_chuva += f" — usada como reserva: {erro_inv.rstrip('.')}"
except requests.RequestException as ex:
    erro_chuva = f"Não consegui acessar a fonte de chuva agora ({ex.__class__.__name__}). Tente de novo ou use outra fonte."
except ValueError as ex:
    erro_chuva = str(ex)

alertas = list(r.alertas) + alertas_prod
if est and est.mediana > 0:
    queda = 100 * (1 - est.ano_seco / est.mediana)
    alertas.insert(0, f"Risco hídrico: em 1 de cada 5 anos a chuva no ciclo fica abaixo de {est.ano_seco:.0f} mm, "
                      f"{queda:.0f}% abaixo da mediana ({est.mediana:.0f} mm). Para a meta de {prod_sc:.0f} sc/ha, "
                      "confira o ZARC do município para esta data de plantio.")

n_total = n_sem + r.n_cobertura

# --------------------------------------------------------------------- saída
with t_rec:
    st.subheader(f"Recomendação para {prod_sc:.0f} sc/ha — {mun_nome}/{uf}")
    nome_epoca = "2ª safra (safrinha)" if epoca == "safrinha" else "Safra de verão"
    nome_sis = "Cerrado (Embrapa)" if r.sistema == "cerrado" else "CFSEMG (MG)"
    id1, id2 = st.columns(2)
    id1.markdown(f"**Produtor:** {produtor or '—'}  \n**Fazenda:** {fazenda or '—'}  \n"
                 f"**GPS:** {f'{gps[0]:.5f}, {gps[1]:.5f}' if gps else '—'}  \n"
                 f"**Município/Estado:** {mun_nome}/{uf}  \n**Época:** {nome_epoca}")
    id2.markdown(f"**Data do plantio:** {plantio:%d/%m/%Y}  \n**Híbrido:** {hib_nome or '—'} ({ciclo} dias)  \n"
                 f"**Sistema:** {nome_sis}  \n**Meta:** {prod_sc:.0f} sc/ha")
    st.divider()
    c1, c2, c3 = st.columns(3)
    c1.metric("N total (kg/ha)", f"{n_total:.0f}")
    c1.caption(f"{n_sem:.0f} na semeadura + {r.n_cobertura:.0f} em cobertura")
    c2.metric("P₂O₅ (kg/ha)", f"{r.p2o5:.0f}")
    c2.caption(f"P no solo: {r.classe_p}. Tudo no plantio.")
    c3.metric("K₂O (kg/ha)", f"{r.k2o:.0f}")
    c3.caption(f"K no solo: {r.classe_k}. " + ("Metade no plantio, metade em cobertura." if r.k2o_cobertura else "Tudo no plantio."))

    st.markdown("**Produtos (kg/ha)**")
    st.dataframe(pd.DataFrame([(a, b, round(c)) for a, b, c in linhas], columns=["Quando", "Produto", "kg/ha"]),
                 hide_index=True)

    st.markdown("**Outros pontos**")
    outros = [
        ("Chuva no ciclo", f"Mediana {est.mediana:.0f} mm; ano seco (1 em 5) {est.ano_seco:.0f} mm. Detalhes na aba 2."
         if est else (erro_chuva or "Sem dados de chuva.")),
        ("Calagem", f"V atual {r.v_atual:.0f}% · CTC {r.ctc:.1f} cmolc/dm³ → {r.calcario_t_ha:.1f} t/ha (PRNT {prnt:.0f}%)"),
        ("Gesso", "Resposta provável (Ca < 0,5 ou m% > 25 em 20–40 cm). Dose pela regra oficial do estado."
         if r.gesso_indicado else "Sem indicação pelos critérios de 20–40 cm."),
        ("Enxofre", f"{r.s_kg_ha:.0f} kg/ha de S por ano" if r.s_kg_ha else "Antecessora já recebeu S: sem dose extra."),
        ("Zinco", "1 a 2 kg/ha de Zn (Zn < 1 mg/dm³)" if r.zn_kg_ha != "0" else f"Zn {zn:.1f} mg/dm³: sem dose."),
    ]
    st.dataframe(pd.DataFrame(outros, columns=["Item", "Recomendação"]), hide_index=True)

    for a in alertas:
        st.warning(a)

    st.markdown("**Balanço do sorgo (kg/ha)**")
    bal = pd.DataFrame({
        "Recomendado": [n_total, r.p2o5, r.k2o],
        "Exportação nos grãos": [prod * r.coef_exportacao[k] for k in ("N", "P2O5", "K2O")],
        "Extração total": [prod * r.coef_extracao[k] for k in ("N", "P2O5", "K2O")],
    }, index=["N", "P₂O₅", "K₂O"]).round(0).astype(int)
    st.dataframe(bal)
    st.caption("O sorgo exporta pouco K nos grãos e devolve boa parte pela palhada (Coelho, 2023).")

    with st.expander("Memória de cálculo"):
        for m in r.memoria:
            st.markdown(f"- {m}")

    relatorio = "\n".join([
        "RECOMENDAÇÃO DE ADUBAÇÃO — SORGO GRANÍFERO",
        f"Produtor: {produtor or '-'}",
        f"Fazenda: {fazenda or '-'}",
        f"GPS da fazenda: {gps[0]:.5f}, {gps[1]:.5f}" if gps else "GPS da fazenda: -",
        f"Município/Estado: {mun_nome}/{uf}",
        f"Época: {'2ª safra (safrinha)' if epoca == 'safrinha' else 'safra de verão'}",
        f"Produtividade esperada: {prod_sc:.0f} sc/ha ({prod:.2f} t/ha; saca de {KG_SACA} kg)",
        f"Sistema de interpretação: {'Cerrado (Embrapa)' if r.sistema == 'cerrado' else 'CFSEMG (MG)'}",
        f"Data do plantio: {plantio:%d/%m/%Y}",
        f"Híbrido: {hib_nome or '-'} (ciclo {ciclo} dias{', do catálogo' if hib else ', informado'})",
        f"Anos de histórico de chuva: {anos}",
        "",
        f"N {n_total:.0f} | P2O5 {r.p2o5:.0f} | K2O {r.k2o:.0f} kg/ha",
        *[f"{a}: {b} {c:.0f} kg/ha" for a, b, c in linhas],
        *[f"{a}: {b}" for a, b in outros],
        (f"Chuva no ciclo ({len(est.totais)} anos, {fonte_chuva}): mediana {est.mediana:.0f} mm, "
         f"ano seco {est.ano_seco:.0f} mm") if est else "",
        "", "Alertas:", *[f"- {a}" for a in alertas],
        "", "Memória de cálculo:", *[f"- {m}" for m in r.memoria],
    ])
    st.download_button("Baixar recomendação (.txt)", relatorio, file_name=f"adubacao_sorgo_{(fazenda or mun_nome).replace(' ', '_')}.txt")

# --------------------------------------------------------------------- chuva
with t_chuva:
    st.subheader(f"Chuva histórica na janela do ciclo — {mun_nome}/{uf}")
    if erro_chuva:
        st.error(erro_chuva)
    elif est:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Média (mm)", f"{est.media:.0f}")
        c2.metric("Mediana (mm)", f"{est.mediana:.0f}")
        c3.metric("Ano seco, 1 em 5 (mm)", f"{est.ano_seco:.0f}")
        if est_nasa and est is not est_nasa and est_nasa.mediana > 0:
            dif = 100 * (est.mediana / est_nasa.mediana - 1)
            c4.metric("NASA, mesma janela (mm)", f"{est_nasa.mediana:.0f}")
            c4.caption(f"Mediana da NASA. A estação dá {dif:+.0f}% em relação a ela.")
        else:
            c4.metric("Anos usados", f"{len(est.totais)}")
        st.caption(f"{len(est.totais)} anos ({est.anos[0]}–{est.anos[-1]}), {ciclo} dias a partir de "
                   f"{plantio:%d}/{MESES[plantio.month - 1]}. Fonte: {fonte_chuva}"
                   f"{f'; {est.anos_descartados} ano(s) descartados por falha nos dados' if est.anos_descartados else ''}.")
        g1, g2 = st.columns([2, 1])
        g1.bar_chart(pd.DataFrame({"Chuva no ciclo (mm)": est.totais}, index=[str(a) for a in est.anos]))
        g2.dataframe(pd.DataFrame({"Mês": [MESES[m - 1] for m in est.mensal],
                                   "Média (mm)": [round(v) for v in est.mensal.values()]}),
                     hide_index=True)
        if avaliadas:
            st.markdown("**Estações avaliadas**")
            st.dataframe(pd.DataFrame([{"Estação": e.nome.title(), "Código": e.codigo, "Responsável": e.responsavel,
                                        "Distância (km)": round(e.distancia_km), "Período": e.periodo,
                                        "Anos completos na janela": len(s.totais) if s else 0} for e, s in avaliadas]),
                         hide_index=True)
        st.caption("Chuva medida num ponto: a estação pode estar a dezenas de km da lavoura. Dados recentes da ANA "
                   "são brutos (ainda não consistidos). O sorgo consome 450–550 mm no ciclo (Embrapa), mas parte vem da "
                   "água guardada no solo no plantio; por isso a chuva do ciclo, sozinha, não mede o risco. "
                   "Para risco por data de plantio, a referência oficial é o ZARC do MAPA.")

with t_rec:
    with st.expander("Fontes e premissas"):
        st.markdown("""
    - **Exportação e extração do sorgo**: Coelho, A. M. *Extração, exportação e ciclagem de nutrientes por híbridos de sorgo granífero*. Embrapa Milho e Sorgo, Comunicado Técnico 258, 2023.
    - **Sistema MG**: Embrapa Milho e Sorgo, Sistema de Produção 2 (9ª ed., 2015), citando a CFSEMG (Alvarez V. et al., 1999).
    - **Sistema Cerrado (P)**: Embrapa Cerrados, Comunicado Técnico 33 (Sousa, Lobato et al.). K no Cerrado usa as classes da CFSEMG.
    - **Antecessora**: soja 15 kg P₂O₅/t e 20 kg K₂O/t; milho 5 kg P₂O₅/t e 3,7 kg K₂O/t (Embrapa CT 33 e CT 142).
    - **Chuva**: estações pluviométricas da Rede Hidrometeorológica Nacional, serviço HidroWeb da ANA (dado consistido quando existe, senão bruto). Comparação e reserva: NASA POWER, PRECTOTCORR (grade de satélite/reanálise). Consumo de 450–550 mm no ciclo: Embrapa Milho e Sorgo (Costa, Couto e Borgonovi).
    - **Coordenadas**: sede do município, base kelvins/municipios-brasileiros (MIT).
    - **Premissas não oficiais**: aproveitamento de 50% do saldo da antecessora; N de semeadura com 25 kg/ha (meio da faixa 20–30); K₂O de manutenção 5 kg/t entre 6 e 8 t/ha.
    - **Fora do escopo**: tabelas oficiais de SP, PR, RS/SC e de outros estados; dose de gesso; boro.
    """)
