"""Recomendação de adubação para sorgo granífero — app Streamlit."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st


def _recarregar_modulos_alterados():
    """Recarrega módulos de sorgo/ cujo arquivo mudou (o servidor às vezes mantém a versão antiga na memória)."""
    import importlib
    import os
    import sys
    for nome in sorted(n for n in sys.modules if n.startswith("sorgo.")):
        mod = sys.modules[nome]
        arq = getattr(mod, "__file__", None)
        if not arq or not os.path.exists(arq):
            continue
        mt = os.path.getmtime(arq)
        if getattr(mod, "_carregado_em", None) != mt:  # sem marca = carregado por versão anterior do app
            mod = importlib.reload(mod)
        mod._carregado_em = mt


_recarregar_modulos_alterados()
from sorgo import (agua, ana, antecessora, chuva, coordenadas, fertilizantes, hibridos, micros, municipios, ph, solo,
                   talhoes)
from sorgo.recomendacao import (EXPORTACAO_ANTECESSORA, Entrada,
                                recomendar, sistema_para)

st.set_page_config(page_title="Adubação do sorgo granífero", page_icon="🌾", layout="wide")

UFS = ["AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB",
       "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"]
KG_SACA = talhoes.KG_SACA  # saca padrão de grãos
MAX_ESTACOES = 10  # quantas estações próximas testar no modo automático
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


@st.cache_data
def lista_municipios():
    return municipios.carregar()


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def serie_nasa(lat: float, lon: float, ini: date, fim: date):
    # Cache por coordenada e período: evita repetir a mesma consulta na NASA POWER.
    return chuva.baixar_nasa(lat, lon, ini, fim)


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def serie_eto_nasa(lat: float, lon: float, ini: date, fim: date, alt: float | None):
    # ETo Penman-Monteith (FAO-56) calculada com os dados diários da NASA POWER.
    return agua.baixar_nasa(lat, lon, ini, fim, alt)


@st.cache_data
def _catalogo(_versao: float):
    return hibridos.carregar()


@st.cache_data
def _epocas(_versao: float):
    return hibridos.carregar_epocas()


def _versao_catalogo() -> float:
    """Data de modificação do catálogo: muda o cache quando a planilha é atualizada."""
    return hibridos.ARQUIVO.stat().st_mtime if hibridos.ARQUIVO.exists() else 0.0


def catalogo_hibridos():
    return _catalogo(_versao_catalogo())


def epocas_catalogo():
    return _epocas(_versao_catalogo())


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
st.caption("Uma recomendação por talhão: local, análise de solo, meta de produtividade, cultura anterior e chuva "
           "histórica. Os valores iniciais são um exemplo. Ferramenta de apoio: a recomendação final é do "
           "engenheiro-agrônomo responsável.")

abas = st.tabs(["1. Fazenda", "2. Talhões", "3. Análise de solo", "4. Cultura antecessora", "5. Plantio",
                "6. Chuva", "7. Ajustes", "8. Fertilizantes e corretivos", "9. Recomendação"])
t_faz, t_tal, t_solo, t_ant, t_pl, t_chuva, t3, t4, t_rec = abas

# --------------------------------------------------------------------- 1. fazenda
with t_faz:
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
    st.caption("Opcional. Vale para os talhões sem GPS próprio; sem ele, usa-se a sede do município.")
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

# --------------------------------------------------------------------- 2. talhões (cadastro)
ss = st.session_state
NOVO = 0  # opção "novo talhão" no seletor
if "cad_talhoes" not in ss:
    ss.cad_talhoes = {1: {"nome": "Talhão 1", "area": 100.0, "lat_txt": "", "lon_txt": "", "alt": None}}  # exemplo
    ss.cad_prox = 2
    ss.update(cad_sel=1, cad_nome="Talhão 1", cad_area=100.0, cad_lat="", cad_lon="", cad_alt="",
              cad_msg=None, cad_confirma=False)


def carregar_form():
    d = ss.cad_talhoes.get(ss.cad_sel, {"nome": "", "area": 0.0, "lat_txt": "", "lon_txt": "", "alt": None})
    alt = d.get("alt")
    ss.update(cad_nome=d["nome"], cad_area=d["area"], cad_lat=d["lat_txt"], cad_lon=d["lon_txt"],
              cad_alt="" if alt is None else f"{alt:g}",
              cad_msg=None, cad_confirma=False)


def salvar_talhao():
    nome, prob = ss.cad_nome.strip(), []
    if not nome:
        prob.append("informe o nome do talhão")
    elif any(v["nome"].strip().lower() == nome.lower() for k, v in ss.cad_talhoes.items() if k != ss.cad_sel):
        prob.append("já existe um talhão com esse nome")
    if not ss.cad_area or ss.cad_area <= 0:
        prob.append("informe a área do talhão")
    alt = None
    if ss.cad_alt.strip():
        try:
            alt = float(ss.cad_alt.strip().replace(".", "").replace(",", ".")) if "," in ss.cad_alt \
                else float(ss.cad_alt.strip())
            if not -10 <= alt <= 3000:
                prob.append("altitude entre 0 e 3.000 m")
        except ValueError:
            prob.append("altitude deve ser um número (m)")
    lat_txt, lon_txt = ss.cad_lat.strip(), ss.cad_lon.strip()
    if lat_txt or lon_txt:
        try:
            coordenadas.ler(lat_txt, "lat")
            coordenadas.ler(lon_txt, "lon")
        except ValueError as ex:
            prob.append(f"GPS inválido ({ex})")
    ss.cad_confirma = False
    if prob:
        ss.cad_msg = ("erro", "Talhão não salvo: " + "; ".join(prob) + ".")
        return
    i = ss.cad_sel
    if i == NOVO:
        i, ss.cad_prox = ss.cad_prox, ss.cad_prox + 1
    ss.cad_talhoes[i] = {"nome": nome, "area": float(ss.cad_area), "lat_txt": lat_txt, "lon_txt": lon_txt,
                         "alt": alt}
    ss.cad_sel = i
    ss.cad_msg = ("ok", f"{nome} salvo.")


def novo_talhao():
    ss.cad_sel = NOVO
    carregar_form()
    ss.cad_nome = f"Talhão {len(ss.cad_talhoes) + 1}"


def apagar_talhao():
    if not ss.cad_confirma:
        ss.cad_confirma = True
        return
    nome = ss.cad_talhoes.pop(ss.cad_sel)["nome"]
    ss.cad_sel = next(iter(ss.cad_talhoes), NOVO)
    carregar_form()
    ss.cad_msg = ("ok", f"{nome} apagado.")


def ponto_do_talhao(d: dict):
    """GPS do talhão; senão o da fazenda; senão a sede do município."""
    if d["lat_txt"]:
        return coordenadas.ler(d["lat_txt"], "lat"), coordenadas.ler(d["lon_txt"], "lon"), "GPS do talhão"
    if gps:
        return gps[0], gps[1], "GPS da fazenda"
    return mun["lat"], mun["lon"], f"sede de {mun_nome}"


# ------------------------------------------------------------- fertilizantes
if "fert" not in ss:
    ss.fert = fertilizantes.lista_padrao()
    ss.fert_prox = max(ss.fert) + 1
    _id = {d["nome"]: i for i, d in ss.fert.items()}
    ss.sel_lanco = []
    ss.sel_semeadura = [_id[n] for n in ("Formulado 08-28-16", "Cloreto de potássio", "Sulfato de zinco",
                                          "Ácido bórico", "Sulfato de cobre", "Sulfato de manganês")]
    ss.sel_cobertura = [_id["Ureia"], _id["Sulfato de amônio"]]
    ss.fe_sel = 1
    ss.fe_msg, ss.fe_confirma = None, False


def carregar_fert():
    d = ss.fert.get(ss.fe_sel, {"nome": "", **{n: 0.0 for n in fertilizantes.NUTRIENTES}})
    ss.fe_nome = d["nome"]
    for n in fertilizantes.NUTRIENTES:
        ss[f"fe_{n}"] = float(d[n])
    ss.fe_msg, ss.fe_confirma = None, False


if "fe_nome" not in ss:
    carregar_fert()


def salvar_fert():
    nome, prob = ss.fe_nome.strip(), []
    if not nome:
        prob.append("informe o nome do produto")
    elif any(v["nome"].strip().lower() == nome.lower() for k, v in ss.fert.items() if k != ss.fe_sel):
        prob.append("já existe um produto com esse nome")
    soma = sum(ss[f"fe_{n}"] for n in fertilizantes.NUTRIENTES)
    if soma <= 0:
        prob.append("informe ao menos uma garantia")
    elif soma > 100:
        prob.append("a soma das garantias passa de 100%")
    ss.fe_confirma = False
    if prob:
        ss.fe_msg = ("erro", "Produto não salvo: " + "; ".join(prob) + ".")
        return
    i = ss.fe_sel
    if i == NOVO:
        i, ss.fert_prox = ss.fert_prox, ss.fert_prox + 1
    ss.fert[i] = {"nome": nome, **{n: float(ss[f"fe_{n}"]) for n in fertilizantes.NUTRIENTES}}
    ss.fe_sel = i
    ss.fe_msg = ("ok", f"{nome} salvo.")


def novo_fert():
    ss.fe_sel = NOVO
    carregar_fert()


def apagar_fert():
    if not ss.fe_confirma:
        ss.fe_confirma = True
        return
    nome = ss.fert.pop(ss.fe_sel)["nome"]
    for m in fertilizantes.MOMENTOS:
        ss[f"sel_{m}"] = [i for i in ss[f"sel_{m}"] if i in ss.fert]
    ss.fe_sel = next(iter(ss.fert), NOVO)
    carregar_fert()
    ss.fe_msg = ("ok", f"{nome} apagado.")


with t_tal:
    st.selectbox("Talhão", [*ss.cad_talhoes, NOVO], key="cad_sel", on_change=carregar_form,
                 format_func=lambda i: ss.cad_talhoes[i]["nome"] if i in ss.cad_talhoes else "— novo talhão —")
    c1, c2 = st.columns(2)
    c1.text_input("Nome do talhão", key="cad_nome")
    c2.number_input("Área do talhão (ha)", min_value=0.0, step=1.0, format="%.1f", key="cad_area")
    c1, c2 = st.columns(2)
    c1.text_input("Altitude média do talhão (m)", key="cad_alt", placeholder="ex.: 750")
    c1, c2 = st.columns(2)
    c1.text_input("Latitude do talhão (GPS)", key="cad_lat", placeholder="-17.7923 ou 17°47'32\"S")
    c2.text_input("Longitude do talhão (GPS)", key="cad_lon", placeholder="-50.9192 ou 50°55'09\"O")
    st.caption("GPS opcional. Sem ele, vale o GPS da fazenda (aba 1); sem esse, a sede do município.")
    b1, b2, b3 = st.columns(3)
    b1.button("Salvar talhão", type="primary", on_click=salvar_talhao)
    b2.button("Novo talhão", on_click=novo_talhao)
    b3.button("Confirmar exclusão" if ss.cad_confirma else "Apagar talhão", on_click=apagar_talhao,
              disabled=ss.cad_sel == NOVO)
    if ss.cad_confirma:
        st.warning(f"Clique em **Confirmar exclusão** para apagar {ss.cad_talhoes[ss.cad_sel]['nome']} "
                   "e os dados dele.")
    if ss.cad_msg:
        (st.success if ss.cad_msg[0] == "ok" else st.error)(ss.cad_msg[1])
    salvo = ss.cad_talhoes.get(ss.cad_sel)
    alt_salva = "" if not salvo or salvo.get("alt") is None else f"{salvo['alt']:g}"
    if salvo is None or (salvo["nome"], salvo["area"], salvo["lat_txt"], salvo["lon_txt"], alt_salva) != \
            (ss.cad_nome.strip(), ss.cad_area, ss.cad_lat.strip(), ss.cad_lon.strip(), ss.cad_alt.strip()):
        st.caption("Há alterações não salvas neste talhão.")
    if ss.cad_talhoes:
        st.markdown("**Talhões salvos**")
        linhas_cad = []
        for d in ss.cad_talhoes.values():
            la, lo, origem = ponto_do_talhao(d)
            linhas_cad.append({"Talhão": d["nome"], "Área (ha)": d["area"],
                               "Altitude (m)": "—" if d.get("alt") is None else f"{d['alt']:g}",
                               "Ponto usado": f"{la:.5f}, {lo:.5f}",
                               "Origem do ponto": origem})
        st.dataframe(pd.DataFrame(linhas_cad), hide_index=True)
        area_br = f"{sum(d['area'] for d in ss.cad_talhoes.values()):,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
        st.caption(f"{len(ss.cad_talhoes)} talhão(ões), {area_br} ha no total. Os talhões ficam guardados enquanto "
                   "o app está aberto.")

# --------------------------------------------------------------------- 3. análise de solo
CAMPOS_TXT = ["ph", "argila", "p", "ca", "mg", "h_al", "zn", "b", "cu", "fe", "mn", "ca_20_40", "m_20_40"]
EXEMPLO_SOLO = solo.Analise(ph=5.1, argila=45, p=7, k=55, ca=2.8, mg=0.9, h_al=4.2, zn=1.4, ca_20_40=0.6, m_20_40=15,
                            origem="exemplo")
if "solo" not in ss:
    ss.solo = {solo.FAZENDA: EXEMPLO_SOLO.como_dict()}
    ss.update(solo_modo="fazenda", solo_via="digitar", solo_msg=None)


def alvo_solo():
    if ss.solo_modo == "sem":
        return None
    return solo.FAZENDA if ss.solo_modo == "fazenda" else ss.get("solo_alvo")


def nome_alvo(chave) -> str:
    return "média da fazenda" if chave == solo.FAZENDA else ss.cad_talhoes.get(chave, {}).get("nome", "?")


def carregar_solo():
    d = ss.solo.get(alvo_solo()) or {}
    for c in CAMPOS_TXT:
        v = d.get(c)
        ss[f"sf_{c}"] = "" if v is None else f"{v:g}".replace(".", ",")
    k = d.get("k")
    ss.sf_k = "" if k is None else f"{k:g}".replace(".", ",")
    ss.sf_k_un = "mg/dm³"
    ss.sf_extrator = d.get("extrator_p", "mehlich")
    ss.sf_ph_metodo = d.get("ph_metodo", "cacl2")
    ss.solo_msg = None


def analise_do_form() -> tuple[solo.Analise | None, list[str]]:
    a, erros = solo.Analise(extrator_p=ss.sf_extrator, ph_metodo=ss.sf_ph_metodo), []
    for c in CAMPOS_TXT + ["k"]:
        try:
            setattr(a, c, solo._num(ss[f"sf_{c}"]))
        except ValueError:
            erros.append(f"{solo.ROTULO[c]}: '{ss[f'sf_{c}']}' não é número")
    if a.k is not None:
        a.k = a.k * {"mg/dm³": 1, "cmolc/dm³": 391, "mmolc/dm³": 39.1}[ss.sf_k_un]
    ruins = {e.split(":")[0] for e in erros}
    return a, erros + [x for x in a.problemas() if x.split(":")[0] not in ruins]


def salvar_solo():
    alvo = alvo_solo()
    if alvo is None:
        ss.solo_msg = ("erro", "Escolha o talhão.")
        return
    a, erros = analise_do_form()
    if erros:
        ss.solo_msg = ("erro", "Análise não salva: " + "; ".join(erros) + ".")
        return
    a.origem = ss.get("sf_origem", "digitada")
    ss.solo[alvo] = a.como_dict()
    ss.solo_msg = ("ok", f"Análise salva ({nome_alvo(alvo)}).")
    ss.sf_origem = "digitada"


def talhao_sem_analise():
    alvo = alvo_solo()
    ss.solo[alvo] = {"sem": True, "origem": "sem análise"}
    carregar_solo()
    ss.solo_msg = ("ok", f"{nome_alvo(alvo)} marcado como sem análise de solo.")


def apagar_solo():
    alvo = alvo_solo()
    if ss.solo.pop(alvo, None) is not None:
        ss.solo_msg = ("ok", f"Análise apagada ({nome_alvo(alvo)}).")
    carregar_solo()
    ss.solo_msg = ("ok", f"Análise apagada ({nome_alvo(alvo)}).")


def pdf_para_form(leitura: solo.LeituraPDF, arquivo: str):
    a = leitura.analise
    for c in CAMPOS_TXT:
        if c in leitura.encontrados:
            ss[f"sf_{c}"] = f"{getattr(a, c):g}".replace(".", ",")
    if "k" in leitura.encontrados:
        ss.sf_k, ss.sf_k_un = f"{a.k:g}".replace(".", ","), "mg/dm³"
    ss.sf_extrator = a.extrator_p
    ss.sf_ph_metodo = a.ph_metodo
    ss.sf_origem = f"PDF {arquivo}"
    ss.solo_via = "digitar"
    ss.solo_msg = ("ok", "Valores do PDF levados para o formulário. Confira cada um e clique em Salvar análise.")


def salvar_excel(lidas: dict):
    n = 0
    por_nome = {d["nome"]: i for i, d in ss.cad_talhoes.items()}
    for nome, a in lidas.items():
        chave = solo.FAZENDA if nome == solo.FAZENDA else por_nome.get(nome)
        if chave is not None and a.completa:
            ss.solo[chave] = a.como_dict()
            n += 1
    carregar_solo()
    ss.solo_msg = ("ok", f"{n} análise(s) da planilha salva(s).")


if "sf_argila" not in ss:
    carregar_solo()

with t_solo:
    c1, c2 = st.columns(2)
    c1.radio("Análise usada nos talhões", ["fazenda", "talhao", "sem"], key="solo_modo", on_change=carregar_solo,
             format_func={"fazenda": "Média da fazenda (uma para todos)", "talhao": "Uma por talhão",
                          "sem": "Não temos análise de solo"}.get)
    if ss.solo_modo != "sem":
        c2.radio("Forma de inserir", ["digitar", "excel", "pdf"], key="solo_via",
                 format_func={"digitar": "Digitar", "excel": "Planilha Excel", "pdf": "PDF do laboratório"}.get)
    if ss.solo_modo == "talhao":
        if not ss.cad_talhoes:
            st.info("Cadastre os talhões na aba 2.")
        else:
            if ss.get("solo_alvo") not in ss.cad_talhoes:
                ss.solo_alvo = next(iter(ss.cad_talhoes))
                carregar_solo()
            st.selectbox("Talhão", list(ss.cad_talhoes), key="solo_alvo", on_change=carregar_solo,
                         format_func=lambda i: ss.cad_talhoes[i]["nome"])

    if ss.solo_modo == "sem":
        st.info("Sem análise de solo, a recomendação de **P e K só repõe o que os grãos exportam** (Embrapa). "
                "Isso supõe solo já corrigido, com teores médios ou acima; em solo pobre a dose fica baixa. "
                "**Calagem, gesso e micronutrientes não são avaliados.** O N não muda, porque não depende da "
                "análise. Se só alguns talhões não tiverem análise, escolha \"Uma por talhão\" e marque esses "
                "talhões como sem análise.")
    elif ss.solo_via == "digitar":
        st.markdown(f"**Análise: {nome_alvo(alvo_solo())}** — camada 0–20 cm")
        c1, c2 = st.columns(2)
        c1.text_input("pH", key="sf_ph", placeholder="ex.: 5,1")
        c2.selectbox("Método do pH", list(solo.METODOS_PH), key="sf_ph_metodo", format_func=solo.METODOS_PH.get)
        c1, c2 = st.columns(2)
        c1.text_input("Argila (%)", key="sf_argila", placeholder="ex.: 45")
        c2.selectbox("Extrator de P", list(solo.EXTRATORES), key="sf_extrator", format_func=solo.EXTRATORES.get)
        c1, c2 = st.columns(2)
        c1.text_input("P (mg/dm³)", key="sf_p", placeholder="ex.: 7,2")
        ck1, ck2 = c2.columns([3, 2])
        ck1.text_input("K", key="sf_k", placeholder="ex.: 55")
        ck2.selectbox("Unidade de K", ["mg/dm³", "cmolc/dm³", "mmolc/dm³"], key="sf_k_un")
        c1, c2 = st.columns(2)
        c1.text_input("Ca (cmolc/dm³)", key="sf_ca")
        c2.text_input("Mg (cmolc/dm³)", key="sf_mg")
        c1, c2 = st.columns(2)
        c1.text_input("H+Al (cmolc/dm³)", key="sf_h_al")
        st.markdown("**Micronutrientes** (opcionais, mg/dm³)")
        c1, c2 = st.columns(2)
        c1.text_input("Zinco – Zn (mg/dm³)", key="sf_zn")
        c2.text_input("Boro – B (mg/dm³)", key="sf_b")
        c1, c2 = st.columns(2)
        c1.text_input("Cobre – Cu (mg/dm³)", key="sf_cu")
        c2.text_input("Ferro – Fe (mg/dm³)", key="sf_fe")
        c1, c2 = st.columns(2)
        c1.text_input("Manganês – Mn (mg/dm³)", key="sf_mn")
        c2.caption("Informe o extrator usado pelo laboratório no laudo guardado (Zn, Cu, Fe e Mn costumam vir "
                   "por Mehlich-1 ou DTPA; B por água quente).")
        st.markdown("**Camada 20–40 cm** (opcional; sem ela o app não avalia o gesso)")
        c1, c2 = st.columns(2)
        c1.text_input("Ca 20–40 cm (cmolc/dm³)", key="sf_ca_20_40")
        c2.text_input("m% 20–40 cm (saturação por Al)", key="sf_m_20_40")
        st.caption("Use vírgula ou ponto nos decimais.")
        b1, b2, b3 = st.columns(3)
        b1.button("Salvar análise", type="primary", on_click=salvar_solo)
        b2.button("Apagar análise", on_click=apagar_solo, disabled=alvo_solo() not in ss.solo)
        if ss.solo_modo == "talhao":
            b3.button("Este talhão não tem análise", on_click=talhao_sem_analise)

    elif ss.solo_via == "excel":
        st.markdown("1. Baixe a planilha modelo (já vem com os talhões cadastrados).\n"
                    "2. Preencha uma linha por talhão — ou só a linha FAZENDA, para a média.\n"
                    "3. Envie a planilha preenchida e clique em Salvar.")
        nomes_tal = [d["nome"] for d in ss.cad_talhoes.values()]
        st.download_button("Baixar planilha modelo", solo.modelo_excel(nomes_tal if ss.solo_modo == "talhao" else []),
                           file_name="analises_solo_modelo.xlsx")
        arq_x = st.file_uploader("Planilha preenchida (.xlsx)", type=["xlsx"], key="solo_xlsx")
        if arq_x:
            try:
                lidas, avisos_x = solo.ler_excel(arq_x, nomes_tal)
            except Exception as ex:  # planilha corrompida ou em outro formato
                lidas, avisos_x = {}, [f"Não consegui ler a planilha ({ex.__class__.__name__})."]
            for a_ in avisos_x:
                st.warning(a_)
            if ss.solo_modo == "fazenda":
                lidas = {k: v for k, v in lidas.items() if k == solo.FAZENDA}
                if not lidas:
                    st.warning("Para a média da fazenda, a planilha precisa de uma linha com talhao = FAZENDA.")
            else:
                lidas = {k: v for k, v in lidas.items() if k != solo.FAZENDA}
            if lidas:
                st.dataframe(pd.DataFrame([{"Talhão": "FAZENDA" if k == solo.FAZENDA else k,
                                            "Situação": "ok" if a.completa else "; ".join(a.problemas())}
                                           for k, a in lidas.items()]), hide_index=True)
                st.button("Salvar análises da planilha", type="primary", on_click=salvar_excel, args=(lidas,),
                          disabled=not any(a.completa for a in lidas.values()))

    else:  # pdf
        st.markdown(f"Envie o laudo em PDF (**{nome_alvo(alvo_solo())}**). O app procura os teores no texto e "
                    "leva os valores para o formulário, para você conferir antes de salvar.")
        st.caption("A leitura depende do leiaute de cada laboratório e pode errar ou não achar valores. "
                   "PDF escaneado (imagem) não tem texto e não é lido.")
        arq_p = st.file_uploader("Laudo (.pdf)", type=["pdf"], key="solo_pdf")
        if arq_p:
            try:
                leitura = solo.ler_pdf(arq_p)
            except Exception as ex:
                leitura = None
                st.error(str(ex) if isinstance(ex, ValueError) else f"Não consegui ler o PDF ({ex.__class__.__name__}).")
            if leitura:
                if leitura.encontrados:
                    st.dataframe(pd.DataFrame([{"Campo": solo.ROTULO[c], "Valor lido": getattr(leitura.analise, c),
                                                "Linha do PDF": linha} for c, linha in leitura.encontrados.items()]),
                                 hide_index=True)
                    faltam = [solo.ROTULO[c] for c, *_ in solo.CAMPOS if c not in leitura.encontrados]
                    if faltam:
                        st.caption("Não encontrados: " + ", ".join(faltam) + ". Complete no formulário.")
                    st.button("Levar para o formulário", type="primary", on_click=pdf_para_form,
                              args=(leitura, arq_p.name))
                else:
                    st.warning("Não encontrei teores no texto deste PDF. Digite os valores ou use a planilha.")
                with st.expander("Texto extraído do PDF"):
                    st.text(leitura.texto[:5000])

    if ss.solo_msg:
        (st.success if ss.solo_msg[0] == "ok" else st.error)(ss.solo_msg[1])
    st.markdown("**Análises salvas**")
    linhas_solo = []

    def situacao(d):
        return "falta" if not d else ("sem análise" if d.get("sem") else "salva")

    if ss.solo_modo == "sem":
        linhas_solo.append({"Análise": "Fazenda inteira", "Situação": "sem análise", "Origem": "—"})
    elif ss.solo_modo == "fazenda":
        d = ss.solo.get(solo.FAZENDA)
        linhas_solo.append({"Análise": "Média da fazenda", "Situação": situacao(d),
                            "Origem": d["origem"] if d else "—"})
    else:
        for i, dt in ss.cad_talhoes.items():
            d = ss.solo.get(i)
            linhas_solo.append({"Talhão": dt["nome"], "Situação": situacao(d),
                                "Origem": d["origem"] if d else "—"})
    st.dataframe(pd.DataFrame(linhas_solo), hide_index=True)

# --------------------------------------------------------------------- 4. cultura antecessora (histórico)
NOVO_REG = 0
if "hist" not in ss:
    # exemplo: soja 2026/27 no talhão 1
    ss.hist = {1: antecessora.Registro(1, 1, "2026/27", "soja", 63.0, "sc", 0.0, 90.0, 80.0, 0.0).como_dict()}
    ss.hist_prox = 2
    ss.update(hist_msg=None, hist_confirma=False, ant_modo="informar", ant_sem=set())


def registros() -> list:
    return [antecessora.Registro(**d) for d in ss.hist.values()]


def carregar_reg():
    d = ss.hist.get(ss.get("hist_sel"))
    if d is None:
        ult = antecessora.mais_recente(registros(), ss.get("hist_tal"))
        d = {"safra": "", "cultura": ult.cultura if ult else "soja", "prod": 0.0, "unidade": "sc",
             "n": 0.0, "p2o5": 0.0, "k2o": 0.0, "s": 0.0}
    for c in ("safra", "cultura", "prod", "unidade", "n", "p2o5", "k2o", "s"):
        ss[f"hf_{c}"] = d[c]
    ss.hist_msg, ss.hist_confirma = None, False


def ao_trocar_talhao_hist():
    lst = antecessora.do_talhao(registros(), ss.hist_tal)
    ss.hist_sel = lst[0].id if lst else NOVO_REG
    carregar_reg()


def salvar_reg():
    i = ss.hist_sel if ss.hist_sel != NOVO_REG else ss.hist_prox
    r = antecessora.Registro(i, ss.hist_tal, ss.hf_safra.strip(), ss.hf_cultura, ss.hf_prod, ss.hf_unidade,
                             ss.hf_n, ss.hf_p2o5, ss.hf_k2o, ss.hf_s)
    prob = antecessora.problemas(r)
    if any(d["talhao_id"] == r.talhao_id and d["safra"] == r.safra and d["cultura"] == r.cultura and d["id"] != i
           for d in ss.hist.values()):
        prob.append("já existe um registro desta cultura nesta safra para o talhão")
    ss.hist_confirma = False
    if prob:
        ss.hist_msg = ("erro", "Registro não salvo: " + "; ".join(prob) + ".")
        return
    if ss.hist_sel == NOVO_REG:
        ss.hist_prox += 1
    ss.hist[i] = r.como_dict()
    ss.hist_sel = i
    ss.hist_msg = ("ok", f"Registro salvo: {antecessora.CULTURAS[r.cultura]} {r.safra}.")


def novo_reg():
    ss.hist_sel = NOVO_REG
    carregar_reg()


def apagar_reg():
    if not ss.hist_confirma:
        ss.hist_confirma = True
        return
    d = ss.hist.pop(ss.hist_sel)
    ao_trocar_talhao_hist()
    ss.hist_msg = ("ok", f"Registro apagado: {antecessora.CULTURAS[d['cultura']]} {d['safra']}.")


def marcar_sem_antecessora():
    ss.ant_sem = ss.ant_sem | {ss.hist_tal}
    ss.hist_msg = ("ok", f"{ss.cad_talhoes[ss.hist_tal]['nome']}: antecessora não será informada.")


def voltar_a_informar():
    ss.ant_sem = ss.ant_sem - {ss.hist_tal}
    ss.hist_msg = ("ok", f"{ss.cad_talhoes[ss.hist_tal]['nome']}: antecessora volta a vir do histórico.")


def tabela_hist(regs, com_talhao=False):
    linhas = []
    for n, r in enumerate(regs):
        linha = {"Safra": r.safra, "Cultura": antecessora.CULTURAS[r.cultura],
                 "Produtividade": f"{r.prod:g} {antecessora.UNIDADES[r.unidade].split(' ')[0]}",
                 "N": r.n, "P₂O₅": r.p2o5, "K₂O": r.k2o, "S": r.s}
        if com_talhao:
            linha = {"Talhão": ss.cad_talhoes.get(r.talhao_id, {}).get("nome", "?"), **linha}
        else:
            linha["Uso"] = "antecessora (usada no cálculo)" if n == 0 else "histórico"
        linhas.append(linha)
    return pd.DataFrame(linhas)


with t_ant:
    ss.setdefault("ant_modo", "informar")
    ss.setdefault("ant_sem", set())
    st.radio("Cultura antecessora", ["informar", "nao"], key="ant_modo", horizontal=True,
             format_func={"informar": "Informar por talhão (histórico)",
                          "nao": "Não informar para a fazenda"}.get)
    if ss.ant_modo == "nao":
        st.info("Sem a cultura antecessora, o cálculo **não dá crédito de P e K** pela sobra da antecessora, "
                "**não reduz o N** (a redução de 20 kg/ha vale após soja) e recomenda os **30 kg/ha de S** do ano "
                "inteiro. O histórico já cadastrado fica guardado e volta a valer se você escolher informar. "
                "Se só alguns talhões não tiverem a informação, escolha \"Informar por talhão\" e marque esses "
                "talhões.")
    elif not ss.cad_talhoes:
        st.info("Cadastre os talhões na aba 2.")
    else:
        if ss.get("hist_tal") not in ss.cad_talhoes:
            ss.hist_tal = next(iter(ss.cad_talhoes))
            ao_trocar_talhao_hist()
        st.selectbox("Talhão", list(ss.cad_talhoes), key="hist_tal", on_change=ao_trocar_talhao_hist,
                     format_func=lambda i: ss.cad_talhoes[i]["nome"] +
                     (" (antecessora não informada)" if i in ss.ant_sem else ""))
        regs_t = antecessora.do_talhao(registros(), ss.hist_tal)
        if ss.get("hist_sel") not in [r.id for r in regs_t] + [NOVO_REG]:
            ao_trocar_talhao_hist()
        if ss.hist_tal in ss.ant_sem:
            st.info(f"{ss.cad_talhoes[ss.hist_tal]['nome']} está marcado para **não informar** a antecessora: sem "
                    "crédito de P e K, sem redução de N e S cheio (30 kg/ha). O histórico abaixo fica guardado, "
                    "mas não entra no cálculo.")
            st.button("Voltar a informar a antecessora deste talhão", on_click=voltar_a_informar)
        st.selectbox("Registro", [r.id for r in regs_t] + [NOVO_REG], key="hist_sel", on_change=carregar_reg,
                     format_func=lambda i: "— novo registro —" if i == NOVO_REG else
                     f"{ss.hist[i]['safra']} — {antecessora.CULTURAS[ss.hist[i]['cultura']]}")
        c1, c2 = st.columns(2)
        c1.text_input("Safra", key="hf_safra", placeholder="ex.: 2026/27")
        c2.selectbox("Cultura antecessora", list(antecessora.CULTURAS), key="hf_cultura",
                     format_func=antecessora.CULTURAS.get)
        c1, c2 = st.columns(2)
        c1.number_input("Produtividade da antecessora", min_value=0.0, step=1.0, key="hf_prod")
        c2.selectbox("Unidade", list(antecessora.UNIDADES), key="hf_unidade", format_func=antecessora.UNIDADES.get)
        st.markdown("**Adubação aplicada na antecessora** (kg/ha, soma de plantio e coberturas)")
        c1, c2 = st.columns(2)
        c1.number_input("N aplicado (kg/ha)", min_value=0.0, step=5.0, key="hf_n")
        c2.number_input("P₂O₅ aplicado (kg/ha)", min_value=0.0, step=5.0, key="hf_p2o5")
        c1, c2 = st.columns(2)
        c1.number_input("K₂O aplicado (kg/ha)", min_value=0.0, step=5.0, key="hf_k2o")
        c2.number_input("S aplicado (kg/ha)", min_value=0.0, step=5.0, key="hf_s")
        b1, b2, b3, b4 = st.columns(4)
        b1.button("Salvar registro", type="primary", on_click=salvar_reg)
        b2.button("Novo registro", on_click=novo_reg)
        b3.button("Confirmar exclusão" if ss.hist_confirma else "Apagar registro", on_click=apagar_reg,
                  disabled=ss.hist_sel == NOVO_REG)
        b4.button("Não informar a antecessora deste talhão", on_click=marcar_sem_antecessora,
                  disabled=ss.hist_tal in ss.ant_sem)
        if ss.hist_confirma:
            st.warning("Clique em **Confirmar exclusão** para apagar este registro.")
        if ss.hist_msg:
            (st.success if ss.hist_msg[0] == "ok" else st.error)(ss.hist_msg[1])
        st.markdown(f"**Histórico de {ss.cad_talhoes[ss.hist_tal]['nome']}**")
        if regs_t:
            st.dataframe(tabela_hist(regs_t), hide_index=True)
            st.caption("A safra mais recente é a antecessora usada no cálculo (crédito de P e K, redução de N "
                       "após soja e desconto do S). O N aplicado fica no histórico, mas não entra no cálculo: "
                       "não há ajuste oficial de N por adubação da antecessora.")
        else:
            st.caption("Sem registros. Sem antecessora, não há crédito de P e K nem redução de N.")
        with st.expander("Histórico de todos os talhões"):
            todos = sorted(registros(), key=lambda r: (ss.cad_talhoes.get(r.talhao_id, {}).get("nome", ""),
                                                       [-x for x in antecessora.chave_safra(r.safra)]))
            todos = [r for r in todos if r.talhao_id in ss.cad_talhoes]
            if todos:
                st.dataframe(tabela_hist(todos, com_talhao=True), hide_index=True)
            else:
                st.caption("Nenhum registro.")

if not ss.cad_talhoes:
    for aba in (t_pl, t_chuva, t3, t_rec):
        with aba:
            st.info("Cadastre e salve ao menos um talhão na aba 2.")
    st.stop()

tal_id = st.sidebar.selectbox("Talhão em análise", list(ss.cad_talhoes),
                              format_func=lambda i: f"{ss.cad_talhoes[i]['nome']} — {ss.cad_talhoes[i]['area']:g} ha")
st.sidebar.caption("As abas 5 a 7 e 9 mostram o talhão escolhido aqui. Cada talhão guarda os próprios dados "
                   "enquanto o app está aberto.")
cad = ss.cad_talhoes[tal_id]


def K(campo: str) -> str:
    """Chave do campo para o talhão em análise: cada talhão guarda os próprios valores."""
    return f"{campo}__t{tal_id}"


# --------------------------------------------------------------------- 5. plantio
ant_nao_informada = ss.ant_modo == "nao" or tal_id in ss.ant_sem
reg_ant = None if ant_nao_informada else antecessora.mais_recente(registros(), tal_id)
ant = reg_ant.cultura if reg_ant else "nenhuma"
txt_ant = f"{antecessora.CULTURAS[ant]} {reg_ant.safra}" if reg_ant else \
    ("não informada (por escolha)" if ant_nao_informada else "não informada (sem registro no histórico)")
cat_hib, avisos_hib = catalogo_hibridos()
nomes_cat = [h.nome for h in cat_hib]
SEM_CATALOGO = "__nao_cadastrado__"
ss.setdefault(K("plantio"), proximo_20_fev(date.today()))
ss.setdefault(K("prod"), 83.0 if tal_id == 1 else 0.0)  # 83 sc/ha: exemplo do talhão 1
ss.setdefault(K("ciclo"), 115)
with t_pl:
    st.markdown(f"**{cad['nome']}** ({cad['area']:g} ha)")
    c1, c2 = st.columns(2)
    epoca = c1.selectbox("Época", list(talhoes.EPOCAS), format_func=talhoes.EPOCAS.get, key=K("epoca"))
    c2.markdown(f"**Cultura antecessora:** {txt_ant}  \n(do histórico, aba 4)")
    c1, c2 = st.columns(2)
    plantio_in = c1.date_input("Data de plantio estimada", format="DD/MM/YYYY", key=K("plantio"))
    prod_in = c2.number_input("Produtividade esperada (sc/ha)", min_value=0.0, max_value=250.0, step=1.0,
                              format="%.0f", key=K("prod"), help=f"Saca de {KG_SACA} kg.")
    if prod_in:
        c2.caption(f"= {prod_in * KG_SACA / 1000:.2f} t/ha".replace(".", ","))
    c1, c2 = st.columns(2)
    sis_in = c1.selectbox("Sistema de interpretação", list(talhoes.SISTEMAS), format_func=talhoes.SISTEMAS.get,
                          key=K("sis"))
    hib_sel = c2.selectbox("Híbrido utilizado", [*nomes_cat, SEM_CATALOGO], key=K("hib"),
                           format_func=lambda h: h if h != SEM_CATALOGO else
                           ("Não cadastrado (informar)" if cat_hib else "Catálogo vazio — informar o híbrido"))
    c1, c2 = st.columns(2)
    hib_nome_in, ciclo_in = "", None
    txt_janela, classe_janela = "não avaliada (híbrido fora do catálogo)", None
    if hib_sel == SEM_CATALOGO:
        hib_nome_in = c1.text_input("Nome do híbrido", key=K("hib_nome"))
        ciclo_in = int(c2.number_input("Ciclo (dias)", min_value=60, max_value=200, step=1, key=K("ciclo"),
                                       help="Híbrido fora do catálogo: ciclo informado pela empresa de sementes."))
    else:
        h_sel = next(h for h in cat_hib if h.nome == hib_sel)
        c1.markdown(f"**Ciclo:** {h_sel.ciclo_dias} dias (colheita mínima no catálogo)  \n"
                    f"{h_sel.ciclo_txt} · florescimento {h_sel.florescimento} · colheita {h_sel.colheita}")
        c2.caption(h_sel.posicionamento)
        # época x população (grade do catálogo)
        ep = epocas_catalogo()
        regs_h = hibridos.regioes_do_hibrido(ep, hib_sel) or list(hibridos.REGIOES)
        sug = hibridos.sugerir_regiao(uf, cad.get("alt"))
        c1, c2 = st.columns(2)
        regiao_in = c1.selectbox("Região geoclimática do catálogo", regs_h, key=K(f"regiao_{hib_sel}"),
                                 index=regs_h.index(sug) if sug in regs_h else None, placeholder="Escolha a região",
                                 format_func=lambda g: f"{g} — {hibridos.REGIOES.get(g, '')}")
        if sug is None:
            c1.caption("Confira a região: pelo estado (e altitude) o app não consegue definir sozinho.")
        elif sug not in regs_h:
            c1.caption(f"Pelo estado, a região seria {sug}, mas o catálogo não indica este híbrido para ela.")
        jan = hibridos.janela(ep, hib_sel, regiao_in, plantio_in) if regiao_in else \
            hibridos.Janela("região não escolhida", "", hibridos.periodo_do_dia(plantio_in))
        msg_jan = {"Recomendado": c2.success, "Competitivo": c2.warning, "Não recomendado": c2.error}.get(
            jan.classificacao, c2.info)
        if jan.classificacao in ("Recomendado", "Competitivo", "Não recomendado"):
            msg_jan(f"Plantio em {jan.periodo}: **{jan.classificacao.lower()}** para {hib_sel} nesta região"
                    + (f". População indicada: {jan.populacao} mil plantas/ha." if jan.populacao else "."))
        elif jan.classificacao == "fora da grade":
            msg_jan(f"Plantio em {jan.periodo}: fora da grade de época do catálogo (janeiro a abril). "
                    "Para plantio de verão, o catálogo indica população ≥ 240 mil plantas/ha.")
        elif regiao_in is None:
            msg_jan("Escolha a região geoclimática para ver a época e a população indicadas no catálogo.")
        else:
            msg_jan(f"O catálogo não traz época e população de {hib_sel} para a região {regiao_in}.")
        classe_janela = jan.classificacao
        txt_janela = ("região geoclimática não escolhida" if regiao_in is None else
                      f"{jan.periodo}, região {regiao_in}: {jan.classificacao}" +
                      (f"; população {jan.populacao} mil pl/ha" if jan.populacao else ""))
        st.caption("Época e população lidas do gráfico do catálogo (cada mês em 4 partes; dias 1–7, 8–15, "
                   "16–23 e 24 em diante é aproximação do app). Use como indicação.")
    st.caption("Cerrado: P pela Embrapa Cerrados; K e N pela CFSEMG." if sistema_para(uf, sis_in) == "cerrado"
               else "CFSEMG (Minas Gerais), via Embrapa Milho e Sorgo.")
    for msg in avisos_hib:
        # aviso sobre um híbrido só aparece quando ele é o escolhido; avisos gerais da planilha sempre
        nome_aviso = msg.split(":")[0]
        if nome_aviso not in nomes_cat or nome_aviso == hib_sel:
            st.warning(msg)
    validos, erros_pl = talhoes.validar(
        [talhoes.Campos(tal_id, cad["nome"], cad["area"], epoca, ant, plantio_in, prod_in, sis_in,
                        None if hib_sel == SEM_CATALOGO else hib_sel, hib_nome_in, ciclo_in)], cat_hib)
    if erros_pl:
        st.error("Falta completar: " + "; ".join(erros_pl[tal_id]) + ".")

if not validos:
    for aba in (t_chuva, t3, t_rec):
        with aba:
            st.info(f"Complete o plantio de {cad['nome']} na aba 5.")
    st.stop()

tal = validos[0]
chave_solo = solo.FAZENDA if ss.solo_modo == "fazenda" else tal_id
an_d = {"sem": True, "origem": "sem análise"} if ss.solo_modo == "sem" else ss.solo.get(chave_solo)
if not an_d:
    for aba in (t_chuva, t3, t_rec):
        with aba:
            st.info(f"Falta a análise de solo de {'a fazenda' if chave_solo == solo.FAZENDA else cad['nome']} (aba 3).")
    st.stop()
txt_alt = "—" if cad.get("alt") is None else f"{cad['alt']:g} m"
NUTRI_PH = {"N": "N", "P2O5": "P₂O₅", "K2O": "K₂O", "S": "S"}
sem_analise = bool(an_d.get("sem"))
an = solo.Analise(origem="sem análise") if sem_analise else solo.Analise(**an_d)
if an.ph is not None:
    ph_agua, ph_aprox = ph.ph_em_agua(an.ph, an.ph_metodo)
    txt_ph = (f"pH {an.ph:g} em CaCl₂ ≈ {ph_agua:g} em água (conversão aproximada: +{ph.DIF_CACL2_AGUA:g})"
              if ph_aprox else f"pH {ph_agua:g} em água").replace(".", ",")
else:
    ph_agua, ph_aprox, txt_ph = None, False, "pH não informado"
txt_analise = "sem análise de solo (P e K por reposição)" if sem_analise else \
    ("média da fazenda" if chave_solo == solo.FAZENDA else "do talhão") + f" ({an.origem})"
argila, extrator, p, k_mg, zn = an.argila, an.extrator_p, an.p, an.k, an.zn
ca_, mg_, hal, ca2, m2 = an.ca, an.mg, an.h_al, an.ca_20_40, an.m_20_40
epoca, ant, plantio, prod_sc, prod = tal.epoca, tal.antecessora, tal.plantio, tal.prod_sc, tal.prod_t
sis_escolha, hib, hib_nome, ciclo = tal.sistema, tal.hibrido_cadastrado, tal.hibrido, tal.ciclo
lat, lon, origem_ponto = ponto_do_talhao(cad)
for aba in (t_chuva, t3, t_rec):
    with aba:
        st.info(f"Talhão: **{tal.nome}** ({tal.area_ha:g} ha) — plantio {plantio:%d/%m/%Y}, "
                f"{talhoes.EPOCAS[epoca].lower()}, meta {prod_sc:.0f} sc/ha. Troque o talhão na barra lateral.")

# --------------------------------------------------------------------- 4. chuva
with t_chuva:
    ss.setdefault("pluv", {})  # {talhão id ou "fazenda": {"arquivo", "serie", "inicio", "fim", "dias"}}
    ss.setdefault("chuva_modo", "publico")
    ss.setdefault("chuva_publica", "ana")
    c1, c2 = st.columns(2)
    c1.radio("Chuva usada nos talhões", ["fazenda", "talhao", "publico"], key="chuva_modo",
             format_func={"fazenda": "Pluviômetro da fazenda (um para todos)",
                          "talhao": "Pluviômetro por talhão",
                          "publico": "Dados públicos (ANA ou NASA)"}.get)
    if ss.chuva_modo == "publico":
        c2.radio("Fonte dos dados públicos", ["ana", "nasa"], key="chuva_publica",
                 format_func={"ana": "Estação da ANA (recomendado)", "nasa": "NASA POWER (satélite)"}.get)
    anos = int(st.number_input("Anos de histórico", 3, 45, 20))

    def salvar_pluv(chave, arquivo, serie):
        dias = sorted(serie)
        ss.pluv[chave] = {"arquivo": arquivo, "serie": serie, "inicio": dias[0], "fim": dias[-1], "dias": len(dias)}
        ss.pluv_msg = ("ok", f"Pluviômetro salvo ({'fazenda' if chave == 'fazenda' else ss.cad_talhoes[chave]['nome']}).")

    def remover_pluv(chave):
        ss.pluv.pop(chave, None)
        ss.pluv_msg = ("ok", "Pluviômetro removido.")

    def form_pluviometro(chave, dono):
        salvo = ss.pluv.get(chave)
        if salvo:
            st.success(f"Pluviômetro {dono}: {salvo['arquivo']} — {salvo['dias']} dias, de "
                       f"{salvo['inicio']:%d/%m/%Y} a {salvo['fim']:%d/%m/%Y}.")
        st.caption("CSV com uma coluna de data e uma de chuva diária (mm): export do INMET, da NASA POWER ou "
                   "planilha do seu pluviômetro salva em CSV. Dia sem registro conta como falha.")
        arq_p = st.file_uploader(f"Arquivo do pluviômetro {dono}", type=["csv", "txt"], key=f"up_pluv_{chave}")
        lido = None
        if arq_p is not None:
            lido = chuva.ler_csv(arq_p.getvalue().decode("utf-8", errors="replace"))
            if lido:
                dias = sorted(lido)
                st.caption(f"Lido: {len(dias)} dias, de {dias[0]:%d/%m/%Y} a {dias[-1]:%d/%m/%Y}.")
            else:
                st.error("Não encontrei datas e chuva no arquivo. Precisa de uma coluna de data e uma de chuva (mm).")
        b1, b2 = st.columns(2)
        b1.button("Salvar pluviômetro", type="primary", key=f"salva_pluv_{chave}", on_click=salvar_pluv,
                  args=(chave, getattr(arq_p, "name", ""), lido), disabled=not lido)
        b2.button("Remover pluviômetro", key=f"remove_pluv_{chave}", on_click=remover_pluv, args=(chave,),
                  disabled=not salvo)

    if ss.chuva_modo == "fazenda":
        form_pluviometro("fazenda", "da fazenda")
    elif ss.chuva_modo == "talhao":
        if ss.get("chuva_tal") not in ss.cad_talhoes:
            ss.chuva_tal = tal_id
        st.selectbox("Talhão do pluviômetro", list(ss.cad_talhoes), key="chuva_tal",
                     format_func=lambda i: ss.cad_talhoes[i]["nome"])
        form_pluviometro(ss.chuva_tal, f"de {ss.cad_talhoes[ss.chuva_tal]['nome']}")
    if ss.get("pluv_msg"):
        (st.success if ss.pluv_msg[0] == "ok" else st.error)(ss.pluv_msg[1])
        ss.pluv_msg = None
    if ss.chuva_modo != "publico":
        st.markdown("**Pluviômetros salvos**")
        if ss.chuva_modo == "fazenda":
            pl = ss.pluv.get("fazenda")
            linhas_pl = [{"Pluviômetro": "Fazenda", "Situação": "salvo" if pl else "falta",
                          "Arquivo": pl["arquivo"] if pl else "—"}]
        else:
            linhas_pl = [{"Talhão": d["nome"], "Situação": "salvo" if ss.pluv.get(i) else "falta",
                          "Arquivo": ss.pluv[i]["arquivo"] if ss.pluv.get(i) else "—"}
                         for i, d in ss.cad_talhoes.items()]
        st.dataframe(pd.DataFrame(linhas_pl), hide_index=True)

    st.divider()
    st.markdown(f"**Chuva de {tal.nome}** (talhão escolhido na barra lateral) — ponto {lat:.5f}, {lon:.5f}, "
                f"{origem_ponto}")
    d_ref = ana.distancia_km(lat, lon, mun["lat"], mun["lon"])
    if d_ref > 80:
        st.warning(f"O ponto está a {d_ref:.0f} km da sede de {mun_nome}. Confira as coordenadas e o município.")
    fonte = {"fazenda": "pluv_fazenda", "talhao": "pluv_talhao"}.get(ss.chuva_modo, ss.chuva_publica)
    est_escolhida, cand_ana, erro_inv = None, [], ""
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
            est_escolhida = st.selectbox("Estação", opcoes, key=K("estacao"),
                                         format_func=lambda c: "Automático: a mais próxima com histórico suficiente"
                                         if c == "auto" else rot[c])
        elif not erro_inv:
            erro_inv = "Nenhuma estação pluviométrica da ANA com histórico a até 60 km."

    st.divider()
    st.markdown("**Demanda hídrica do sorgo (ETc = Kc × ETo)**")
    ss.setdefault("eto_csv", None)  # {"arquivo", "serie"} — vale para a fazenda
    c1, c2 = st.columns(2)
    fonte_eto = c1.radio("ETo usada", ["nasa", "csv"], key="eto_fonte",
                         format_func={"nasa": "Calculada com dados da NASA POWER (automático)",
                                      "csv": "CSV de ETo (BR-DWGD/DataClimaBR, INMET ou estação da fazenda)"}.get)
    dias_emerg = int(c2.number_input("Dias da semeadura à emergência", 2, 20, 5, 1, key=K("dias_emerg"),
                                     help="Sem fonte: valor de partida. Ajuste ao solo, à umidade e à temperatura "
                                          "do plantio."))
    if fonte_eto == "csv":
        arq_eto = st.file_uploader("CSV com coluna de data e coluna de ETo (mm/dia)", type=["csv", "txt"],
                                   key="eto_up")
        if arq_eto is not None and (ss.eto_csv or {}).get("arquivo") != arq_eto.name:
            lido_eto = agua.ler_csv_eto(arq_eto.getvalue().decode("utf-8", errors="replace"))
            if lido_eto:
                ss.eto_csv = {"arquivo": arq_eto.name, "serie": lido_eto}
            else:
                st.error("Não encontrei datas e ETo no arquivo. Precisa de uma coluna de data e uma coluna "
                         "com ETo, ET0 ou evapotranspiração no cabeçalho.")
        if ss.eto_csv:
            s_eto = ss.eto_csv["serie"]
            st.caption(f"ETo salva: {ss.eto_csv['arquivo']} — {len(s_eto)} dias, "
                       f"{min(s_eto):%d/%m/%Y} a {max(s_eto):%d/%m/%Y}.")

with t3:
    st.markdown("**Adubação corretiva de P**")
    if sistema_para(uf, sis_escolha) != "cerrado":
        p_corr = False
        nc_pct, anos_corr = 80, 1
        st.caption("Não se aplica: no sistema CFSEMG a tabela já define a dose pela classe de P.")
    else:
        p_corr = st.checkbox("Usar adubação corretiva de P (Embrapa Cerrados)", key=K("usa_pcorr"),
                             help="Desligada: a dose de P é só a manutenção (reposição da exportação).")
        c2, c3 = st.columns(2)
        nc_pct = c2.selectbox("Nível crítico", [80, 90], key=K("nc"), disabled=not p_corr,
                              format_func=lambda x: f"{x}% do potencial")
        anos_corr = int(c3.number_input("Aplicar a correção em (anos)", 1, 10, 1, key=K("anos_corr"),
                                        disabled=not p_corr))
        if not p_corr:
            st.caption("Corretiva desligada: com P baixo ou médio, a recomendação avisa quanto faltaria para corrigir.")
    st.markdown(f"**Cultura antecessora:** {txt_ant} (histórico na aba 4)")
    if reg_ant:
        st.caption(f"Produtividade {reg_ant.prod_t:.2f} t/ha · aplicados: N {reg_ant.n:g}, P₂O₅ {reg_ant.p2o5:g}, "
                   f"K₂O {reg_ant.k2o:g}, S {reg_ant.s:g} kg/ha")
    ya = reg_ant.prod_t if reg_ant else 0.0
    pa = reg_ant.p2o5 if reg_ant else 0.0
    ka = reg_ant.k2o if reg_ant else 0.0
    s_ant = reg_ant.s if reg_ant else 0.0
    ref = EXPORTACAO_ANTECESSORA.get(ant)
    c1, c2, c3 = st.columns(3)
    epa = c1.number_input("Exportação P₂O₅ (kg/t)", 0.0, 100.0, float(ref["P2O5"]) if ref else 0.0, 0.1,
                          key=K(f"epa_{ant}"), help="Padrão: Embrapa (soja e milho). Para outras, informe.")
    eka = c2.number_input("Exportação K₂O (kg/t)", 0.0, 100.0, float(ref["K2O"]) if ref else 0.0, 0.1, key=K(f"eka_{ant}"))
    if sem_analise:
        depois = False
        c3.caption("Sem análise de solo: o saldo da antecessora entra como crédito.")
    else:
        depois = c3.selectbox("Análise de solo feita", [False, True], key=K("depois"),
                              format_func=lambda x: "Depois da colheita da antecessora" if x else "Antes da antecessora")
    c1, c2, c3 = st.columns(3)
    apr = c1.number_input("Aproveitamento do saldo (%)", 0, 100, 50, 5, help="Premissa, não é valor oficial.", key=K("apr"))
    c2.caption(f"S da antecessora descontado dos 30 kg/ha do ano: {s_ant:g} kg/ha.")
    n_adj = c3.number_input("Ajuste manual de N (kg/ha, ±)", -100.0, 100.0, 0.0, 5.0, key=K("n_adj"))

    st.markdown("**Correção da dose pelo pH (opcional)**")
    fator_ph = {}
    if ph_agua is None:
        st.caption("Sem pH na análise de solo: correção indisponível.")
    else:
        st.caption(f"{txt_ph}. Fator proposto = 100 ÷ % de assimilação no pH (Embrapa, 1980, em Lopes & "
                   "Guilherme, ANDA 2000; entre os pontos da tabela, interpolação linear). Você decide se usa e "
                   "qual fator.")
        st.warning("A tabela é uma estimativa geral, de 1980, sem distinguir solo nem cultura. Aumentar a dose "
                   "não substitui a calagem: corrigir a acidez costuma ser o caminho mais eficiente.")
        cols = st.columns(4)
        for col, (nut, rot) in zip(cols, NUTRI_PH.items()):
            assim = ph.assimilacao(ph_agua, nut)
            prop = ph.fator_correcao(ph_agua, nut)
            col.markdown(f"**{rot}**: assimilação {assim:.0f}% · fator proposto {prop:g}".replace(".", ","))
            usar = col.checkbox(f"Usar fator no {rot}", key=K(f"usa_ph_{nut}"))
            f = col.number_input(f"Fator {rot}", min_value=0.5, max_value=5.0, value=float(prop), step=0.05,
                                 key=K(f"fat_ph_{nut}_{prop:g}"), disabled=not usar)
            if usar:
                fator_ph[nut] = f

with t4:
    st.caption("Valem para todos os talhões da fazenda.")
    st.markdown("**Calagem**")
    c1, c2 = st.columns(2)
    v2 = c1.number_input("V% desejado", 0.0, 100.0, 60.0, 1.0, help="Cerrado: 50–60% (Embrapa).", key="v2")
    prnt = c2.number_input("PRNT do calcário (%)", 1.0, 150.0, 85.0, 1.0, key="prnt")
    st.markdown("**Fertilizantes disponíveis**")
    st.caption("Garantias típicas de mercado, em % do peso; confira o rótulo do seu produto e corrija aqui.")
    st.selectbox("Produto", [*ss.fert, NOVO], key="fe_sel", on_change=carregar_fert,
                 format_func=lambda i: ss.fert[i]["nome"] if i in ss.fert else "— novo produto —")
    st.text_input("Nome do produto", key="fe_nome")
    cols = st.columns(4)
    for j, n in enumerate(fertilizantes.NUTRIENTES):
        cols[j % 4].number_input(f"{fertilizantes.ROTULO[n]} (%)", 0.0, 100.0, step=0.5, format="%.1f", key=f"fe_{n}")
    b1, b2, b3 = st.columns(3)
    b1.button("Salvar produto", type="primary", on_click=salvar_fert)
    b2.button("Novo produto", on_click=novo_fert)
    b3.button("Confirmar exclusão" if ss.fe_confirma else "Apagar produto", on_click=apagar_fert,
              disabled=ss.fe_sel == NOVO)
    if ss.fe_confirma:
        st.warning(f"Clique em **Confirmar exclusão** para apagar {ss.fert[ss.fe_sel]['nome']}.")
    if ss.fe_msg:
        (st.success if ss.fe_msg[0] == "ok" else st.error)(ss.fe_msg[1])

    st.markdown("**Produtos que você vai usar**")
    st.caption("Escolha os produtos de cada momento; o app calcula a dose de cada um para chegar o mais perto "
               "possível do total recomendado e avisa quando a diferença passa de ±10%. Valem para todos os talhões.")
    for m, rot in fertilizantes.MOMENTOS.items():
        ss[f"sel_{m}"] = [i for i in ss[f"sel_{m}"] if i in ss.fert]
        st.multiselect(rot, list(ss.fert), key=f"sel_{m}", format_func=lambda i: ss.fert[i]["nome"])

# --------------------------------------------------------------------- cálculos
e = Entrada(uf=uf, sistema=sis_escolha, epoca=epoca, argila=argila, extrator_p=extrator, p=p, k_mg_dm3=k_mg,
            ca=ca_, mg=mg_, h_al=hal, zn=zn, b=an.b, cu=an.cu, mn=an.mn, ca_subsuperficie=ca2, m_subsuperficie=m2, v_desejado=v2, prnt=prnt,
            produtividade=prod, p_corretivo=p_corr, nc_cerrado_pct=nc_pct, anos_correcao_p=anos_corr, antecessora=ant,
            prod_antecessora=ya, p2o5_antecessora=pa, k2o_antecessora=ka,
            exp_p2o5_antecessora=epa if (ref or epa) else None, exp_k2o_antecessora=eka if (ref or eka) else None,
            sem_analise=sem_analise, fator_ph=fator_ph, analise_depois_antecessora=depois, aproveitamento_saldo=apr / 100, s_antecessora=s_ant, ajuste_n=n_adj,
            exportacao=hib.exportacao if hib else {}, extracao=hib.extracao if hib else {},
            extracao_media_catalogo=micros.media_catalogo(cat_hib))
r = recomendar(e)
alvos = fertilizantes.Alvos(n_plantio=r.n_semeadura, n_cobertura=r.n_cobertura, p2o5=r.p2o5,
                            k2o_plantio=r.k2o_semeadura, k2o_cobertura=r.k2o_cobertura, s=r.s_kg_ha,
                            micros={n: d.dose for n, d in r.micros.items()})
escolha = [(m, ss.fert[i]) for m in fertilizantes.MOMENTOS for i in ss[f"sel_{m}"] if i in ss.fert]
fech = fertilizantes.fechar(alvos, escolha)
alertas_prod = fech.alertas

# chuva
est, est_nasa, fonte_chuva, erro_chuva, avaliadas = None, None, "", "", []
fonte_reserva = False
ini, fim = chuva.periodo_download(plantio, ciclo, anos)
try:
    if fonte in ("pluv_talhao", "pluv_fazenda"):
        pl = ss.pluv.get(tal_id if fonte == "pluv_talhao" else "fazenda")
        if not pl:
            raise ValueError("Falta o pluviômetro " + ("deste talhão" if fonte == "pluv_talhao" else "da fazenda")
                             + ": envie e salve o arquivo na aba 6.")
        est = chuva.estatisticas(pl["serie"], plantio, ciclo)
        fonte_chuva = (f"pluviômetro {'do talhão' if fonte == 'pluv_talhao' else 'da fazenda'} "
                       f"({pl['arquivo']})")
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
                       f"a {e_ok.distancia_km:.0f} km do ponto ({origem_ponto})")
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

# demanda hídrica
dem, fen, erro_agua, fonte_agua = None, None, "", ""
prem = agua.Premissas(dias_semeadura_emergencia=dias_emerg)
try:
    if not hib or getattr(hib, "florescimento_dae", None) is None or getattr(hib, "emissao_dae", None) is None:
        raise ValueError("Demanda hídrica só para híbridos do catálogo com florescimento e emissão da panícula.")
    fen = agua.fenologia(hib.florescimento_dae, hib.emissao_dae, prem)
    if fonte_eto == "csv":
        if not ss.eto_csv:
            raise ValueError("Envie o CSV de ETo na aba 6 ou use a NASA POWER.")
        dem = agua.demanda(ss.eto_csv["serie"], plantio, fen, prem)
        fonte_agua = f"ETo do arquivo {ss.eto_csv['arquivo']}"
    else:
        ini_e, fim_e = agua.periodo_download(plantio, fen, anos, prem)
        with st.spinner("Calculando a ETo com os dados da NASA POWER…"):
            dem = agua.demanda(serie_eto_nasa(round(lat, 4), round(lon, 4), ini_e, fim_e, cad.get("alt")),
                               plantio, fen, prem)
        fonte_agua = "ETo Penman-Monteith (FAO-56) com dados da NASA POWER"
except requests.RequestException as ex:
    erro_agua = f"Não consegui acessar a NASA POWER agora ({ex.__class__.__name__}). Tente de novo ou use um CSV de ETo."
except ValueError as ex:
    erro_agua = str(ex)

alertas = list(r.alertas) + alertas_prod
if classe_janela == "Não recomendado":
    alertas.insert(0, f"Pelo catálogo, o plantio de {hib_nome} nesta data não é recomendado ({txt_janela}).")
if not reg_ant:
    alertas.insert(0, ("Cultura antecessora não informada" if ant_nao_informada else
                       "Cultura antecessora sem registro no histórico (aba 4)") +
                   ": sem crédito de P e K, sem redução de N e S cheio (30 kg/ha).")
elif antecessora.chave_safra(reg_ant.safra)[1] < plantio.year - 1:
    alertas.insert(0, f"A antecessora mais recente registrada é da safra {reg_ant.safra}, distante do plantio em "
                      f"{plantio:%m/%Y}. Confira se falta registrar a cultura imediatamente anterior (aba 4).")
if est and est.mediana > 0:
    queda = 100 * (1 - est.ano_seco / est.mediana)
    alertas.insert(0, f"Risco hídrico: em 1 de cada 5 anos a chuva no ciclo fica abaixo de {est.ano_seco:.0f} mm, "
                      f"{queda:.0f}% abaixo da mediana ({est.mediana:.0f} mm). Para a meta de {prod_sc:.0f} sc/ha, "
                      "confira o ZARC do município para esta data de plantio.")

n_total = r.n_semeadura + r.n_cobertura

# --------------------------------------------------------------------- saída
with t_rec:
    st.subheader(f"{tal.nome}: recomendação para {prod_sc:.0f} sc/ha")
    nome_epoca = "2ª safra (safrinha)" if epoca == "safrinha" else "Safra de verão"
    nome_sis = "Cerrado (Embrapa)" if r.sistema == "cerrado" else "CFSEMG (MG)"
    id1, id2 = st.columns(2)
    id1.markdown(f"**Produtor:** {produtor or '—'}  \n**Fazenda:** {fazenda or '—'}  \n"
                 f"**Ponto:** {lat:.5f}, {lon:.5f} ({origem_ponto})  \n"
                 f"**Município/Estado:** {mun_nome}/{uf}  \n**Talhão:** {tal.nome} ({tal.area_ha:g} ha)  \n"
                 f"**Altitude:** {txt_alt}  \n"
                 f"**Análise de solo:** {txt_analise}")
    id2.markdown(f"**Época:** {nome_epoca}  \n**Antecessora:** {txt_ant}  \n"
                 f"**Data do plantio:** {plantio:%d/%m/%Y}  \n**Híbrido:** {hib_nome or '—'} ({ciclo} dias)  \n"
                 f"**Sistema:** {nome_sis}  \n**Meta:** {prod_sc:.0f} sc/ha")
    st.divider()
    if fator_ph:
        st.caption("Doses com correção pelo pH escolhida na aba 7: " +
                   ", ".join(f"{NUTRI_PH[n]} × {f:g}" for n, f in fator_ph.items()).replace(".", ",") + ".")
    c1, c2, c3 = st.columns(3)
    c1.metric("N total (kg/ha)", f"{n_total:.0f}")
    c1.caption(f"{r.n_semeadura:.0f} no plantio + {r.n_cobertura:.0f} em cobertura")
    c2.metric("P₂O₅ (kg/ha)", f"{r.p2o5:.0f}")
    c2.caption(f"P no solo: {r.classe_p}. Tudo no plantio.")
    c3.metric("K₂O (kg/ha)", f"{r.k2o:.0f}")
    c3.caption(f"K no solo: {r.classe_k}. " + ("Metade no plantio, metade em cobertura." if r.k2o_cobertura else "Tudo no plantio."))

    st.markdown("**Nutrientes recomendados (total da safra)**")
    tot = [{"Nutriente": "N", "kg/ha": f"{n_total:.0f}", "Como foi definido": "tabela oficial (aba 7 para ajustes)"},
           {"Nutriente": "P₂O₅", "kg/ha": f"{r.p2o5:.0f}", "Como foi definido": f"P {r.classe_p}"},
           {"Nutriente": "K₂O", "kg/ha": f"{r.k2o:.0f}", "Como foi definido": f"K {r.classe_k}"},
           {"Nutriente": "S", "kg/ha": f"{r.s_kg_ha:.0f}", "Como foi definido": "30 kg/ha por ano, menos o da antecessora"}]
    for n, d in r.micros.items():
        como = (f"extração {d.coef_g_t:.1f} g/t ({d.origem}) × {prod:.2f} t/ha" if d.coef_g_t is not None
                else "sem coeficiente no híbrido, na Embrapa e no catálogo")
        if d.teor is not None:
            como += f" · solo {d.teor:g} mg/dm³, {d.classe} (só informação)"
        tot.append({"Nutriente": n, "kg/ha": f"{d.dose:.2f}", "Como foi definido": como})
    st.dataframe(pd.DataFrame(tot), hide_index=True)
    fe_coef = (hib.extracao.get("Fe") if hib else None) or micros.EXTRACAO_EMBRAPA["Fe"]
    st.caption(f"Micronutrientes: dose = extração total do híbrido × produtividade; sem coeficiente do híbrido, média "
               f"da Embrapa (Coelho, 2023, CT 258); sem ela (caso do B), média dos híbridos do catálogo. Ferro sem dose (a Embrapa não recomenda Fe no solo); "
               f"extração estimada {fe_coef * prod / 1000:.1f} kg/ha de Fe, só como informação.")

    st.markdown("**Produtos e doses (kg/ha)**")
    if fech.doses:
        st.dataframe(pd.DataFrame([(a_, b_, f"{c_:.1f}") for a_, b_, c_ in fech.doses if c_ >= 0.05],
                                  columns=["Quando", "Produto", "kg/ha"]), hide_index=True)
        st.markdown("**Fechamento: recomendado × entregue pelos produtos**")
        st.dataframe(pd.DataFrame([{**b_, "Recomendado (kg/ha)": f"{b_['Recomendado (kg/ha)']:.2f}",
                                    "Entregue (kg/ha)": f"{b_['Entregue (kg/ha)']:.2f}",
                                    "Diferença": "—" if b_["Diferença"] is None else f"{b_['Diferença']:+.0f}%"}
                                   for b_ in fech.balanco]), hide_index=True)
        st.caption("Folga aceita: ±10%. Para fechar o que falta, inclua ou troque produtos na aba 8.")
    else:
        st.info("Escolha os produtos na aba 8 para o app calcular as doses.")

    st.markdown("**Outros pontos**")
    outros = [
        ("Chuva no ciclo", f"Mediana {est.mediana:.0f} mm; ano seco (1 em 5) {est.ano_seco:.0f} mm. Detalhes na aba 6."
         if est else (erro_chuva or "Sem dados de chuva.")),
        ("Demanda hídrica", f"≈ {dem.media:.0f} mm da emergência à maturidade (ano exigente, 1 em 5: "
                            f"{dem.ano_exigente:.0f} mm). Estimativa; detalhes na aba 6." if dem
         else (erro_agua or "Não calculada.")),
        ("Calagem", "Sem análise de solo: não calculada." if r.calcario_t_ha is None else
         f"V atual {r.v_atual:.0f}% · CTC {r.ctc:.1f} cmolc/dm³ → {r.calcario_t_ha:.1f} t/ha (PRNT {prnt:.0f}%)"),
        ("Gesso", "Sem análise de 20–40 cm: não avaliado." if r.gesso_indicado is None else
         "Resposta provável (Ca < 0,5 ou m% > 25 em 20–40 cm). Dose pela regra oficial do estado."
         if r.gesso_indicado else "Sem indicação pelos critérios de 20–40 cm."),
        ("Enxofre", f"{r.s_kg_ha:.0f} kg/ha de S por ano" if r.s_kg_ha else "Antecessora já recebeu S: sem dose extra."),
    ]
    st.dataframe(pd.DataFrame(outros, columns=["Item", "Recomendação"]), hide_index=True)

    for a in alertas:
        st.warning(a)

    if ph_agua is not None:
        st.markdown("**Aproveitamento estimado pela acidez do solo**")
        doses_ph = {"N": n_total, "P2O5": r.p2o5, "K2O": r.k2o, "S": r.s_kg_ha}
        st.dataframe(pd.DataFrame([{
            "Nutriente": NUTRI_PH[n], "Assimilação no pH (%)": round(ph.assimilacao(ph_agua, n)),
            "Recomendado (kg/ha)": round(d), "Não aproveitado (kg/ha)": round(d * (1 - ph.assimilacao(ph_agua, n) / 100)),
        } for n, d in doses_ph.items()]), hide_index=True)
        st.caption(f"{txt_ph}. Estimativa geral (Embrapa, 1980, em Lopes & Guilherme, ANDA 2000), "
                   "útil para mostrar o efeito da acidez; não é medida do talhão.")

    st.markdown(f"**Balanço do sorgo para {prod_sc:.0f} sc/ha**")
    origem_coef = f"híbrido {hib.nome} (catálogo)" if hib and hib.exportacao else "Embrapa (Coelho, 2023)"
    recom = {"N": n_total, "P2O5": r.p2o5, "K2O": r.k2o, "S": r.s_kg_ha}
    rot_n = {"N": "N", "P2O5": "P₂O₅", "K2O": "K₂O", "S": "S", "Ca": "Ca", "Mg": "Mg"}
    linhas_bal = []
    for k in hibridos.MACROS:
        ex, et = r.coef_exportacao.get(k), r.coef_extracao.get(k)
        if ex is None and et is None:
            continue
        linhas_bal.append({"Nutriente": rot_n[k],
                           "Recomendado (kg/ha)": round(recom[k]) if k in recom else "—",
                           "Exportação nos grãos (kg/ha)": round(prod * ex) if ex is not None else "—",
                           "Extração total (kg/ha)": round(prod * et) if et is not None else "—"})
    st.dataframe(pd.DataFrame(linhas_bal), hide_index=True)
    st.caption(f"Coeficientes por tonelada de grão: {origem_coef}. Grande parte do K extraído volta ao solo "
               "pela palhada; a exportação é o que sai da área com os grãos.")

    with st.expander("Memória de cálculo"):
        for m in r.memoria:
            st.markdown(f"- {m}")

    relatorio = "\n".join([
        "RECOMENDAÇÃO DE ADUBAÇÃO — SORGO GRANÍFERO",
        f"Produtor: {produtor or '-'}",
        f"Fazenda: {fazenda or '-'}",
        f"GPS da fazenda: {gps[0]:.5f}, {gps[1]:.5f}" if gps else "GPS da fazenda: -",
        f"Município/Estado: {mun_nome}/{uf}",
        f"Talhão: {tal.nome} ({tal.area_ha:g} ha)",
        f"Ponto do talhão: {lat:.5f}, {lon:.5f} ({origem_ponto})",
        f"Altitude média do talhão: {cad['alt']:g} m" if cad.get("alt") is not None else "Altitude média do talhão: -",
        f"Análise de solo: {txt_analise}",
        txt_ph,
        ("Correção pelo pH: " + ", ".join(f"{n} x {f:g}" for n, f in fator_ph.items())) if fator_ph
        else "Correção pelo pH: não usada",
        f"Cultura antecessora: {txt_ant}" + (f" — {reg_ant.prod_t:.2f} t/ha; aplicados N {reg_ant.n:g}, "
                                             f"P2O5 {reg_ant.p2o5:g}, K2O {reg_ant.k2o:g}, S {reg_ant.s:g} kg/ha"
                                             if reg_ant else ""),
        f"Época: {'2ª safra (safrinha)' if epoca == 'safrinha' else 'safra de verão'}",
        f"Produtividade esperada: {prod_sc:.0f} sc/ha ({prod:.2f} t/ha; saca de {KG_SACA} kg)",
        f"Sistema de interpretação: {'Cerrado (Embrapa)' if r.sistema == 'cerrado' else 'CFSEMG (MG)'}",
        f"Data do plantio: {plantio:%d/%m/%Y}",
        f"Híbrido: {hib_nome or '-'} (ciclo {ciclo} dias{', do catálogo' if hib else ', informado'})",
        f"Época no catálogo: {txt_janela}",
        f"Anos de histórico de chuva: {anos}",
        "",
        f"Total recomendado (kg/ha): N {n_total:.0f} | P2O5 {r.p2o5:.0f} | K2O {r.k2o:.0f} | S {r.s_kg_ha:.0f} | "
        + " | ".join(f"{n} {d.dose:.2f}" for n, d in r.micros.items()),
        "Produtos:", *[f"- {a}: {b} {c:.1f} kg/ha" for a, b, c in fech.doses if c >= 0.05],
        "Recomendado x entregue:",
        *[f"- {b['Item']}: {b['Recomendado (kg/ha)']:.2f} x {b['Entregue (kg/ha)']:.2f} ({b['Situação']})"
          for b in fech.balanco],
        *[f"{a}: {b}" for a, b in outros],
        (f"Chuva no ciclo ({len(est.totais)} anos, {fonte_chuva}): mediana {est.mediana:.0f} mm, "
         f"ano seco {est.ano_seco:.0f} mm") if est else "",
        (f"Demanda hídrica estimada ({len(dem.totais)} anos, {fonte_agua}): média {dem.media:.0f} mm, "
         f"ano exigente {dem.ano_exigente:.0f} mm") if dem else "",
        "", "Alertas:", *[f"- {a}" for a in alertas],
        "", "Memória de cálculo:", *[f"- {m}" for m in r.memoria],
    ])
    st.download_button("Baixar recomendação (.txt)", relatorio, file_name=f"adubacao_sorgo_{(fazenda or mun_nome).replace(' ', '_')}_{tal.chave}.txt")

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

    st.subheader("Demanda hídrica do sorgo — estimativa")
    if erro_agua:
        st.warning(erro_agua)
    elif dem:
        emerg = plantio + timedelta(days=prem.dias_semeadura_emergencia)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Média no ciclo (mm)", f"{dem.media:.0f}")
        c2.metric("Ano exigente, 1 em 5 (mm)", f"{dem.ano_exigente:.0f}")
        c3.metric("Pico médio (mm/dia)", f"{max(x.etc for x in dem.diaria):.1f}".replace(".", ","))
        c4.metric("Maturidade (DAE)", f"{fen.maturidade:.0f}")
        st.caption(f"{hib.nome}: emergência ≈ {emerg:%d/%m} ({prem.dias_semeadura_emergencia} dias após a semeadura), "
                   f"maturidade ≈ {fen.maturidade:.0f} DAE. {len(dem.totais)} anos ({dem.anos[0]}–{dem.anos[-1]}). "
                   f"Fonte: {fonte_agua}"
                   f"{f'; {dem.anos_descartados} ano(s) descartados por falha nos dados' if dem.anos_descartados else ''}.")
        g1, g2 = st.columns([2, 1])
        g1.line_chart(pd.DataFrame({"Consumo do sorgo, ETc (mm/dia)": [x.etc for x in dem.diaria],
                                    "ETo de referência (mm/dia)": [x.eto for x in dem.diaria]},
                                   index=pd.Index([x.dae for x in dem.diaria], name="DAE")))
        g2.dataframe(pd.DataFrame([{"Período": n, "DAE": f"{a:.0f}–{b:.0f}", "mm": round(mm)}
                                   for n, a, b, mm in dem.por_periodo]), hide_index=True)
        if est:
            st.caption(f"A chuva acima cobre {ciclo} dias a partir da semeadura; a demanda vai da emergência à "
                       "maturidade fisiológica. As janelas não são iguais: compare com cuidado.")
        with st.expander("Premissas da demanda hídrica"):
            def _br(x):
                return f"{x:g}".replace(".", ",")
            st.markdown(f"""
- **Kc (FAO, sorgo granífero)**: {_br(prem.kc_ini)} até o estádio 2; sobe até {_br(prem.kc_mid)} no emborrachamento (meio da faixa 1,0–1,15); constante até o grão pastoso; cai até {_br(prem.kc_end)} na maturidade. O encaixe das fases da FAO nos estádios é hipótese.
- **Estádios 1–3**: DAE do Kansas (K-State MF3234, pontos médios) em escala proporcional ao florescimento do híbrido (referência {_br(prem.ref_florescimento)} DAE).
- **Estádio 4**: emissão da panícula − {_br(prem.estadio4_antes_emissao)} dias (hipótese). **Estádio 5**: florescimento − {_br(prem.emborrachamento_antes_flor)} dias (MF3234 + C687).
- **Grão pastoso** +{_br(prem.pastoso_apos_flor)} dias e **maturidade** +{_br(prem.maturidade_apos_flor)} dias após o florescimento (K-State MF2174). Grão leitoso no meio entre espigamento e grão pastoso (hipótese).
- **Catálogo**: florescimento e emissão da panícula pela média de mín e máx; supõe que o florescimento conta da emergência.
- **Semeadura → emergência**: {prem.dias_semeadura_emergencia} dias (sem fonte; ajustável acima).
- Demanda sem estresse hídrico e sem ajuste climático do Kc. Não é balanço hídrico: não considera a água guardada no solo.
""")

with t_rec:
    with st.expander("Fontes e premissas"):
        st.markdown("""
- **Exportação e extração do sorgo**: Coelho, A. M. *Extração, exportação e ciclagem de nutrientes por híbridos de sorgo granífero*. Embrapa Milho e Sorgo, Comunicado Técnico 258, 2023.
- **Sistema MG**: Embrapa Milho e Sorgo, Sistema de Produção 2 (9ª ed., 2015), citando a CFSEMG (Alvarez V. et al., 1999).
- **Sistema Cerrado (P)**: Embrapa Cerrados, Comunicado Técnico 33 (Sousa, Lobato et al.). K no Cerrado usa as classes da CFSEMG.
- **Antecessora**: soja 15 kg P₂O₅/t e 20 kg K₂O/t; milho 5 kg P₂O₅/t e 3,7 kg K₂O/t (Embrapa CT 33 e CT 142).
- **Chuva**: estações pluviométricas da Rede Hidrometeorológica Nacional, serviço HidroWeb da ANA (dado consistido quando existe, senão bruto). Comparação e reserva: NASA POWER, PRECTOTCORR (grade de satélite/reanálise). Consumo de 450–550 mm no ciclo: Embrapa Milho e Sorgo (Costa, Couto e Borgonovi).
- **Demanda hídrica**: ETc = Kc × ETo (Allen et al., FAO-56, 1998). ETo Penman-Monteith com dados da NASA POWER ou de CSV (ex.: BR-DWGD, Xavier et al., 2022). Kc do sorgo granífero: FAO. Estádios: K-State MF3234, C687 e MF2174, com o florescimento e a emissão da panícula do catálogo.
- **Coordenadas**: sede do município, base kelvins/municipios-brasileiros (MIT).
- **Premissas não oficiais**: aproveitamento de 50% do saldo da antecessora; N de semeadura com 25 kg/ha (meio da faixa 20–30); K₂O de manutenção 5 kg/t entre 6 e 8 t/ha.
- **Fora do escopo**: tabelas oficiais de SP, PR, RS/SC e de outros estados; dose de gesso; boro.
""")
