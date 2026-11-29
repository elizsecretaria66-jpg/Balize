"""
Motor de Conciliação Bancária Automática (acesso ao banco de dados).
As regras de decisão ficam em conciliacao_core.py (puras e testadas).

1. MATCH PERFEITO: mesmo valor + datas a até 3 dias -> CONCILIADO.
2. SUGESTÃO: mesmo valor + datas entre 4 e 7 dias -> SUGESTAO (o usuário aprova
   ou rejeita na tela). Comprovante sem data lido: sugere se o valor for único.
3. CATEGORIZAÇÃO: toda transação ainda sem categoria recebe a categoria da regra
   De/Para cuja palavra-chave aparece na descrição do extrato ou do comprovante.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Documento,
    RegraCategorizacao,
    StatusConciliacao,
    StatusProcessamento,
    TransacaoBancaria,
)
from app.services.conciliacao_core import DIAS_MATCH_PERFEITO, casar, casar_sem_data, escolher_regra


def _documentos_disponiveis(db: Session, empresa_id: str) -> list[Documento]:
    """Comprovantes lidos com valor e ainda não vinculados a nenhuma transação."""
    ja_vinculados = select(TransacaoBancaria.documento_id_fk).where(
        TransacaoBancaria.empresa_id == empresa_id,
        TransacaoBancaria.documento_id_fk.isnot(None),
    )
    return (
        db.query(Documento)
        .filter(
            Documento.empresa_id == empresa_id,
            Documento.status_processamento == StatusProcessamento.PROCESSADO,
            Documento.valor_total.isnot(None),
            ~Documento.id.in_(ja_vinculados),
        )
        .all()
    )


def processar_conciliacao(empresa_id: str, db: Session) -> dict:
    detalhes = {"conciliados": [], "sugestoes": [], "categorizados_automaticamente": [], "sem_match": []}

    pendentes = (
        db.query(TransacaoBancaria)
        .filter(
            TransacaoBancaria.empresa_id == empresa_id,
            TransacaoBancaria.status_conciliacao == StatusConciliacao.PENDENTE,
        )
        .all()
    )
    documentos = _documentos_disponiveis(db, empresa_id)
    com_data = [d for d in documentos if d.data_emissao is not None]
    sem_data = [d for d in documentos if d.data_emissao is None]

    ligados: dict[str, Documento] = {}  # id da transação -> comprovante vinculado agora

    for transacao, documento, dif_dias in casar(pendentes, com_data):
        transacao.documento_id_fk = documento.id
        if dif_dias <= DIAS_MATCH_PERFEITO:
            transacao.status_conciliacao = StatusConciliacao.CONCILIADO
            detalhes["conciliados"].append(transacao.id)
        else:
            transacao.status_conciliacao = StatusConciliacao.SUGESTAO
            detalhes["sugestoes"].append(transacao.id)
        ligados[transacao.id] = documento

    restantes = [t for t in pendentes if t.id not in ligados]
    for transacao, documento in casar_sem_data(restantes, sem_data):
        transacao.documento_id_fk = documento.id
        transacao.status_conciliacao = StatusConciliacao.SUGESTAO
        detalhes["sugestoes"].append(transacao.id)
        ligados[transacao.id] = documento

    # Categorização automática de tudo que ainda não tem categoria
    regras = db.query(RegraCategorizacao).filter_by(empresa_id=empresa_id).all()
    if regras:
        sem_categoria = (
            db.query(TransacaoBancaria)
            .filter(TransacaoBancaria.empresa_id == empresa_id, TransacaoBancaria.categoria_id.is_(None))
            .all()
        )
        for transacao in sem_categoria:
            doc = ligados.get(transacao.id) or (transacao.documento if transacao.documento_id_fk else None)
            regra = escolher_regra([transacao.descricao_extrato, doc.descricao if doc else None], regras)
            if regra is not None:
                transacao.categoria_id = regra.categoria_id_fk
                detalhes["categorizados_automaticamente"].append(transacao.id)

    detalhes["sem_match"] = [
        t.id for t in pendentes if t.status_conciliacao == StatusConciliacao.PENDENTE
    ]
    db.commit()

    return {
        "conciliados": len(detalhes["conciliados"]),
        "sugestoes": len(detalhes["sugestoes"]),
        "categorizados_automaticamente": len(detalhes["categorizados_automaticamente"]),
        "sem_match": len(detalhes["sem_match"]),
        "detalhes": detalhes,
    }
