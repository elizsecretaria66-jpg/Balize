"""
Regras de conciliação (puras: sem banco de dados), para poderem ser testadas.

Os objetos recebidos só precisam ter os atributos usados aqui:
  transação:  .data, .valor, .descricao_extrato
  documento:  .valor_total, .data_emissao, .descricao
  regra:      .palavra_chave
"""

import re
import unicodedata
from difflib import SequenceMatcher

TOLERANCIA_VALOR = 0.01
DIAS_MATCH_PERFEITO = 3
DIAS_MATCH_SUGESTAO = 7


def _normalizar(txt: str | None) -> str:
    base = unicodedata.normalize("NFKD", (txt or "").lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", base).strip()


def similaridade(a: str | None, b: str | None) -> float:
    """0 a 1: quão parecidas são duas descrições (desempata valores iguais)."""
    na, nb = _normalizar(a), _normalizar(b)
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


def casar(transacoes: list, documentos: list) -> list[tuple]:
    """
    Pareia transações e documentos de mesmo valor e data próxima (até 7 dias).
    A escolha é global: os pares mais próximos em data (e, no empate, com
    descrição mais parecida) são atribuídos primeiro; cada transação e cada
    documento é usado no máximo uma vez.
    Retorna [(transacao, documento, diferenca_em_dias)].
    """
    candidatos = []
    for i, t in enumerate(transacoes):
        for j, d in enumerate(documentos):
            if d.valor_total is None or d.data_emissao is None:
                continue
            if abs(float(d.valor_total) - float(t.valor)) > TOLERANCIA_VALOR:
                continue
            dif = abs((t.data - d.data_emissao).days)
            if dif > DIAS_MATCH_SUGESTAO:
                continue
            candidatos.append((dif, -similaridade(t.descricao_extrato, d.descricao), i, j))

    candidatos.sort()
    usados_t, usados_d, pares = set(), set(), []
    for dif, _, i, j in candidatos:
        if i in usados_t or j in usados_d:
            continue
        usados_t.add(i)
        usados_d.add(j)
        pares.append((transacoes[i], documentos[j], dif))
    return pares


def casar_sem_data(transacoes: list, documentos_sem_data: list) -> list[tuple]:
    """
    Comprovantes cuja data não foi lida: só sugere o par quando o valor é único
    dos dois lados (uma única transação e um único comprovante com aquele valor).
    Retorna [(transacao, documento)].
    """
    pares = []
    for d in documentos_sem_data:
        if d.valor_total is None:
            continue
        mesmos_t = [t for t in transacoes if abs(float(t.valor) - float(d.valor_total)) <= TOLERANCIA_VALOR]
        mesmos_d = [
            x for x in documentos_sem_data
            if x.valor_total is not None and abs(float(x.valor_total) - float(d.valor_total)) <= TOLERANCIA_VALOR
        ]
        if len(mesmos_t) == 1 and len(mesmos_d) == 1:
            pares.append((mesmos_t[0], d))
    return pares


def escolher_regra(textos: list[str | None], regras: list):
    """Regra De/Para cuja palavra-chave aparece em algum dos textos (a mais longa vence)."""
    candidatas = [
        r for r in regras
        if r.palavra_chave and any(t and r.palavra_chave.upper() in t.upper() for t in textos)
    ]
    return max(candidatas, key=lambda r: len(r.palavra_chave)) if candidatas else None
