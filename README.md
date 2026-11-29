# Adubação do sorgo granífero

App em Streamlit que recomenda N, P₂O₅ e K₂O para sorgo granífero, **talhão a talhão**, a partir de:

- **local de plantio** (estado e município, com coordenadas da sede);
- **análise de solo** (argila, P, K, Ca, Mg, H+Al, Zn e subsuperfície);
- **extração e exportação** da cultura (Embrapa, 2023);
- **cultura antecessora** e a adubação que ela recebeu (saldo aplicado − exportado);
- **produtividade esperada**;
- **chuva histórica** na janela do ciclo, buscada automaticamente nas estações pluviométricas da ANA (com a NASA POWER como comparação e reserva).

Ferramenta de apoio: a recomendação final é do engenheiro-agrônomo responsável.

## Como o app está organizado

1. **Fazenda**: produtor, fazenda, GPS, município e estado.
2. **Talhões**: cadastro de um talhão por vez (nome, área, altitude média e GPS opcional), com os botões Salvar, Novo e Apagar. O ponto de cada talhão segue a prioridade: GPS do talhão → GPS da fazenda → sede do município.
3. **Análise de solo** (com pH em CaCl₂ ou água): média da fazenda, uma por talhão ou sem análise (só reposição de P e K). Entrada digitada, por planilha Excel ou por PDF do laboratório (leitura aproximada, conferida no formulário).
4. **Cultura antecessora**: histórico por talhão (safra, cultura, produtividade e N, P₂O₅, K₂O e S aplicados), com Salvar, Novo e Apagar. A safra mais recente é a antecessora usada no cálculo.
5. **Plantio** do talhão escolhido na barra lateral: época, data de plantio estimada, produtividade esperada (sc/ha), sistema de interpretação e híbrido.
6. **Chuva e demanda hídrica**: pluviômetro da fazenda, pluviômetro por talhão (envio de CSV com Salvar/Remover) ou dados públicos (estação da ANA ou NASA), e 7. **Ajustes** (P corretivo opcional — desligado por padrão —, exportação da antecessora, aproveitamento do saldo, ajuste de N): também do talhão escolhido.
8. **Fertilizantes e corretivos**: V% desejado, PRNT e a lista editável de fertilizantes (garantias de N, P₂O₅, K₂O, S, B, Cu, Mn e Zn), com Salvar/Novo/Apagar. O usuário escolhe os produtos de cada momento (a lanço, semeadura, cobertura); o app calcula a dose de cada um para fechar o total recomendado (mínimos quadrados não negativos sobre o desvio relativo) e avisa quando a diferença passa de ±10%.
9. **Recomendação** do talhão escolhido.

Os dados ficam só na sessão aberta: ao fechar o app, eles se perdem (salvar e abrir o projeto da fazenda é o próximo passo).

## Rodar no computador

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Publicar no Streamlit Community Cloud

1. Entre em https://share.streamlit.io com a conta do GitHub.
2. **Create app** → escolha este repositório, branch `main`, arquivo `app.py`.
3. **Deploy**. Cada novo commit na `main` atualiza o app.

## Catálogo de híbridos

`data/catalogo_sorgo.xlsx` traz os híbridos da Sementes Oilema (Portfólio Sorgo+ 2027) e é lido pelo app:

- **Aba `Hibridos`**: uma linha por híbrido. O app usa o ciclo (colheita mínima, em dias, para a janela de chuva), florescimento, colheita, posicionamento e os coeficientes de **extração e exportação por tonelada de grão** (N, P₂O₅, K₂O, S, Ca e Mg em kg/t; B, Cu, Fe, Mn e Zn em g/t), de ensaio da Sementes Oilema. Coeficiente em branco = padrão da Embrapa (Coelho, 2023).
- **Aba `Epoca_Populacao_Lista`**: época de plantio × população por híbrido e região geoclimática, lida do gráfico do catálogo (indicativa).
- **Aba `Notas_Catalogo`**: fonte e observações.

Para incluir ou corrigir um híbrido, edite a planilha mantendo os nomes das colunas e envie para o GitHub.

## Estrutura

| Arquivo | O que faz |
|---|---|
| `app.py` | Interface |
| `sorgo/recomendacao.py` | Tabelas, coeficientes e cálculo (com a fonte de cada número) |
| `sorgo/ana.py` | Estações pluviométricas e séries diárias da ANA (HidroWeb) |
| `sorgo/chuva.py` | Download da NASA POWER, leitura de CSV e estatísticas da janela do ciclo |
| `sorgo/agua.py` | Demanda hídrica por DAE: estádios por híbrido, Kc (FAO-56) e ETo Penman-Monteith (NASA POWER ou CSV) (mostrada na aba 6) |
| `sorgo/solo.py` | Análise de solo: validação, planilha modelo, leitura de Excel e de PDF |
| `sorgo/antecessora.py` | Histórico de culturas por talhão |
| `sorgo/talhoes.py` | Tabela de talhões da fazenda e validação |
| `sorgo/hibridos.py` + `data/catalogo_sorgo.xlsx` | Catálogo de híbridos (ciclo, coeficientes, época e população) |
| `sorgo/municipios.py` + `data/municipios.csv` | Coordenadas dos 5.570 municípios |
| `tests/` | Testes (`python -m pytest`) |

## Fontes

- **Exportação e extração do sorgo**: Coelho, A. M. *Extração, exportação e ciclagem de nutrientes por híbridos de sorgo granífero*. Embrapa Milho e Sorgo, Comunicado Técnico 258, 2023.
- **Micronutrientes (B, Cu, Mn, Zn)**: dose = extração total do híbrido (catálogo, g/t) × produtividade esperada. Sem coeficiente do híbrido, usa a média da Embrapa (Coelho, 2023, CT 258, Tabela 2: Cu 66,68; Mn 632; Zn 386 g/ha para 6,53 t/ha). Sem referência da Embrapa (caso do B, que o CT 258 não traz), usa a média dos híbridos do catálogo que informam o coeficiente. Fe sem dose (Embrapa Cerrados, Doc. 80, não recomenda Fe no solo). A análise de solo é mostrada pela faixa adequada do Doc. 80, só como informação.
- **Sistema MG (CFSEMG)**: Embrapa Milho e Sorgo, *Cultivo do Sorgo*, Sistema de Produção 2, 9ª ed., 2015 — classes de P e K, doses por faixa de produtividade, manutenção, −20 kg/ha de N após soja, Zn, S, critérios de gesso.
- **Sistema Cerrado (P)**: Embrapa Cerrados, Comunicado Técnico 33 — classes de P, nível crítico, capacidade tampão e dose corretiva.
- **Exportação de soja e milho**: Embrapa Cerrados CT 33 (P₂O₅) e Embrapa CT 142 (K₂O).
- **Chuva (principal)**: estações da Rede Hidrometeorológica Nacional, serviço público HidroWeb da ANA (`telemetriaws1.ana.gov.br`). Vale o dado consistido quando existe; o recente é bruto.
- **Chuva (comparação e reserva)**: NASA POWER, parâmetro `PRECTOTCORR` (precipitação diária corrigida, desde 1981). Demanda hídrica de referência de 450–550 mm no ciclo: Embrapa Milho e Sorgo (Costa, Couto e Borgonovi).
- **Demanda hídrica (`sorgo/agua.py`)**: ETc = Kc × ETo (Allen et al., FAO-56, 1998); ETo Penman-Monteith calculada com Tmax, Tmin, UR, vento a 2 m e radiação da NASA POWER, ou lida de CSV (ex.: BR-DWGD/DataClimaBR, Xavier et al., 2022). Kc do sorgo granífero: FAO Land & Water (0,4 inicial; 1,0–1,15 intermediária; 0,55 final). Estádios: K-State MF3234 (Ciampitti, 2015), C687 (1998) e MF2174 (Rogers & Sothers, 1996), com o florescimento e a emissão da panícula do catálogo.
- **Municípios**: [kelvins/municipios-brasileiros](https://github.com/kelvins/municipios-brasileiros) (licença MIT).

- **pH e aproveitamento dos nutrientes**: Quadro 1 de Lopes & Guilherme, *Uso eficiente de fertilizantes e corretivos agrícolas*, Boletim Técnico 4, ANDA, 3ª ed., 2000, citando EMBRAPA (1980). pH em CaCl₂ convertido para água somando 0,6 (diferença média relatada em Ciência Rural, 1996, e PAB 25(4), 1990) — conversão aproximada.

## Premissas e limites

- Premissas **não oficiais**, editáveis no app: aproveitamento de 50% do saldo da antecessora; N de semeadura calculado com 25 kg/ha (meio da faixa 20–30); K₂O de manutenção de 5 kg/t entre 6 e 8 t/ha (interpolado).
- K no modo Cerrado usa as classes da CFSEMG.
- Correção da dose pelo pH: opcional, por nutriente, com fator escolhido pelo usuário (proposta = 100 ÷ % de assimilação; interpolação linear entre os pontos da tabela). A tabela é uma estimativa geral; corrigir a acidez com calagem costuma ser mais eficiente do que aumentar a dose.
- Não implementado: tabelas oficiais de SP (Boletim 100), PR, RS/SC e demais estados (o app usa a CFSEMG como referência e avisa); dose de gesso; boro; ajuste de N para antecessoras que não sejam soja.
- Demanda hídrica é estimativa: os estádios 1–3 vêm do Kansas em escala proporcional ao florescimento do híbrido; estádio 4 = emissão da panícula − 5 dias (hipótese); grão leitoso no meio entre espigamento e grão pastoso (hipótese); semeadura → emergência = 5 dias (sem fonte, ajustar); encaixe das fases FAO do Kc nos estádios é hipótese. Supõe que o florescimento do catálogo conta da emergência. Kc sem ajuste climático (FAO-56 eq. 62).
- Chuva total não é balanço hídrico. Para risco por data de plantio, use o ZARC (MAPA).
- A estação da ANA mede chuva num ponto, que pode estar a dezenas de km da lavoura. A NASA POWER vem de grade de satélite/reanálise e, no teste em Rio Verde-GO, deu chuva bem menor que a estação local. O app aceita CSV do pluviômetro da fazenda, que é a melhor fonte quando existe.
