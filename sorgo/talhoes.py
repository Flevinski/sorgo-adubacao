"""Talhões da fazenda: campos preenchidos no app -> lista validada de Talhao."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sorgo.hibridos import Hibrido

KG_SACA = 60

EPOCAS = {"safrinha": "2ª safra (safrinha)", "safra": "Safra de verão"}
ANTECESSORAS = {"soja": "Soja", "milho": "Milho", "feijao": "Feijão", "algodao": "Algodão",
                "pasto": "Pastagem / braquiária", "pousio": "Pousio", "outra": "Outra",
                "nenhuma": "Não informada"}
SISTEMAS = {"auto": "Automático pelo estado", "cerrado": "Cerrado (Embrapa)", "mg": "Minas Gerais (CFSEMG)"}


@dataclass
class Talhao:
    id: int             # identificador interno: não muda quando o talhão é renomeado
    nome: str
    area_ha: float
    epoca: str          # chave de EPOCAS
    antecessora: str    # chave de ANTECESSORAS
    plantio: date
    prod_sc: float
    sistema: str        # chave de SISTEMAS
    hibrido: str
    ciclo: int
    hibrido_cadastrado: Hibrido | None = None

    @property
    def prod_t(self) -> float:
        return self.prod_sc * KG_SACA / 1000

    @property
    def chave(self) -> str:
        return f"t{self.id}"


@dataclass
class Campos:
    """O que o usuário preencheu para um talhão (pode estar incompleto)."""
    id: int
    nome: str = ""
    area_ha: float | None = None
    epoca: str = "safrinha"
    antecessora: str = "soja"
    plantio: date | None = None
    prod_sc: float | None = None
    sistema: str = "auto"
    hibrido_catalogo: str | None = None   # nome no catálogo, ou None = não cadastrado
    hibrido_nome: str = ""                # usado quando não cadastrado
    ciclo: int | None = None              # usado quando não cadastrado


def validar(campos: list[Campos], catalogo: list[Hibrido]) -> tuple[list[Talhao], dict[int, list[str]]]:
    """Retorna (talhões válidos, problemas por id de talhão)."""
    por_nome = {h.nome: h for h in catalogo}
    nomes = [c.nome.strip().lower() for c in campos]
    ok, erros = [], {}
    for c in campos:
        prob = []
        nome = c.nome.strip()
        if not nome:
            prob.append("informe o nome do talhão")
        elif nomes.count(nome.lower()) > 1:
            prob.append("nome repetido em outro talhão")
        if not c.area_ha or c.area_ha <= 0:
            prob.append("informe a área plantada")
        if c.epoca not in EPOCAS:
            prob.append("escolha a época")
        if c.antecessora not in ANTECESSORAS:
            prob.append("escolha a cultura antecessora")
        if c.plantio is None:
            prob.append("informe a data de plantio")
        if c.prod_sc is None or not 10 <= c.prod_sc <= 250:
            prob.append("produtividade esperada entre 10 e 250 sc/ha")
        hib = por_nome.get(c.hibrido_catalogo) if c.hibrido_catalogo else None
        if hib:
            ciclo, hib_nome = hib.ciclo_dias, hib.nome
        else:
            ciclo, hib_nome = c.ciclo, c.hibrido_nome.strip()
            if not ciclo or not 60 <= ciclo <= 200:
                prob.append("informe o ciclo do híbrido (60 a 200 dias)")
        if prob:
            erros[c.id] = prob
            continue
        ok.append(Talhao(c.id, nome, float(c.area_ha), c.epoca, c.antecessora, c.plantio, float(c.prod_sc),
                         c.sistema if c.sistema in SISTEMAS else "auto", hib_nome, int(ciclo), hib))
    return ok, erros
