# Adubação do sorgo granífero

App em Streamlit que recomenda N, P₂O₅ e K₂O para sorgo granífero a partir de:

- **local de plantio** (estado e município, com coordenadas da sede);
- **análise de solo** (argila, P, K, Ca, Mg, H+Al, Zn e subsuperfície);
- **extração e exportação** da cultura (Embrapa, 2023);
- **cultura antecessora** e a adubação que ela recebeu (saldo aplicado − exportado);
- **produtividade esperada**;
- **chuva histórica** na janela do ciclo, buscada automaticamente nas estações pluviométricas da ANA (com a NASA POWER como comparação e reserva).

Ferramenta de apoio: a recomendação final é do engenheiro-agrônomo responsável.

## Rodar no computador

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Publicar no Streamlit Community Cloud

1. Entre em https://share.streamlit.io com a conta do GitHub.
2. **Create app** → escolha este repositório, branch `main`, arquivo `app.py`.
3. **Deploy**. Cada novo commit na `main` atualiza o app.

## Estrutura

| Arquivo | O que faz |
|---|---|
| `app.py` | Interface |
| `sorgo/recomendacao.py` | Tabelas, coeficientes e cálculo (com a fonte de cada número) |
| `sorgo/ana.py` | Estações pluviométricas e séries diárias da ANA (HidroWeb) |
| `sorgo/chuva.py` | Download da NASA POWER, leitura de CSV e estatísticas da janela do ciclo |
| `sorgo/municipios.py` + `data/municipios.csv` | Coordenadas dos 5.570 municípios |
| `tests/` | Testes (`python -m pytest`) |

## Fontes

- **Exportação e extração do sorgo**: Coelho, A. M. *Extração, exportação e ciclagem de nutrientes por híbridos de sorgo granífero*. Embrapa Milho e Sorgo, Comunicado Técnico 258, 2023.
- **Sistema MG (CFSEMG)**: Embrapa Milho e Sorgo, *Cultivo do Sorgo*, Sistema de Produção 2, 9ª ed., 2015 — classes de P e K, doses por faixa de produtividade, manutenção, −20 kg/ha de N após soja, Zn, S, critérios de gesso.
- **Sistema Cerrado (P)**: Embrapa Cerrados, Comunicado Técnico 33 — classes de P, nível crítico, capacidade tampão e dose corretiva.
- **Exportação de soja e milho**: Embrapa Cerrados CT 33 (P₂O₅) e Embrapa CT 142 (K₂O).
- **Chuva (principal)**: estações da Rede Hidrometeorológica Nacional, serviço público HidroWeb da ANA (`telemetriaws1.ana.gov.br`). Vale o dado consistido quando existe; o recente é bruto.
- **Chuva (comparação e reserva)**: NASA POWER, parâmetro `PRECTOTCORR` (precipitação diária corrigida, desde 1981). Demanda hídrica de referência de 450–550 mm no ciclo: Embrapa Milho e Sorgo (Costa, Couto e Borgonovi).
- **Municípios**: [kelvins/municipios-brasileiros](https://github.com/kelvins/municipios-brasileiros) (licença MIT).

## Premissas e limites

- Premissas **não oficiais**, editáveis no app: aproveitamento de 50% do saldo da antecessora; N de semeadura calculado com 25 kg/ha (meio da faixa 20–30); K₂O de manutenção de 5 kg/t entre 6 e 8 t/ha (interpolado).
- K no modo Cerrado usa as classes da CFSEMG.
- Não implementado: tabelas oficiais de SP (Boletim 100), PR, RS/SC e demais estados (o app usa a CFSEMG como referência e avisa); dose de gesso; boro; ajuste de N para antecessoras que não sejam soja.
- Chuva total não é balanço hídrico. Para risco por data de plantio, use o ZARC (MAPA).
- A estação da ANA mede chuva num ponto, que pode estar a dezenas de km da lavoura. A NASA POWER vem de grade de satélite/reanálise e, no teste em Rio Verde-GO, deu chuva bem menor que a estação local. O app aceita CSV do pluviômetro da fazenda, que é a melhor fonte quando existe.
