"""Transações (listagem/ações), Documentos (listagem), Lançamentos (a pagar/receber) e Dashboard."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Documento,
    LancamentoFinanceiro,
    StatusConciliacao,
    StatusLancamento,
    StatusProcessamento,
    TipoDocumento,
    TipoLancamento,
    TipoTransacao,
    TransacaoBancaria,
)
from app.models import PlanoDeContas
from app.schemas import DocumentoOut, TransacaoBancariaOut, TransacaoDetalhadaOut
from app.seguranca import Acesso, acesso_atual, exigir_empresa

router = APIRouter(prefix="/api/v1", tags=["financeiro"])


# ---------- Transações ----------
def _nome_legivel(caminho: str | None) -> str | None:
    """Nome original do arquivo (gravado como <id>__<nome>)."""
    if not caminho:
        return None
    arquivo = caminho.replace("\\", "/").split("/")[-1]
    return arquivo.split("__", 1)[1] if "__" in arquivo else arquivo


@router.get("/transacoes", response_model=list[TransacaoDetalhadaOut])
def listar_transacoes(
    empresa_id: str,
    status: StatusConciliacao | None = None,
    db: Session = Depends(get_db),
    acesso: Acesso = Depends(acesso_atual),
):
    exigir_empresa(db, acesso, empresa_id)
    q = (
        db.query(TransacaoBancaria, Documento, PlanoDeContas)
        .outerjoin(Documento, TransacaoBancaria.documento_id_fk == Documento.id)
        .outerjoin(PlanoDeContas, TransacaoBancaria.categoria_id == PlanoDeContas.id)
        .filter(TransacaoBancaria.empresa_id == empresa_id)
    )
    if status:
        q = q.filter(TransacaoBancaria.status_conciliacao == status)
    linhas = q.order_by(TransacaoBancaria.data.desc(), TransacaoBancaria.descricao_extrato).limit(500).all()

    resultado = []
    for transacao, doc, cat in linhas:
        item = TransacaoDetalhadaOut.model_validate(transacao)
        if doc is not None:
            item.documento_descricao = doc.descricao or _nome_legivel(doc.url_arquivo_local)
            item.documento_valor = float(doc.valor_total) if doc.valor_total is not None else None
            item.documento_data = doc.data_emissao
        if cat is not None:
            item.categoria_nome = f"{cat.codigo} · {cat.nome_categoria}"
        resultado.append(item)
    return resultado


class VincularIn(BaseModel):
    documento_id: str


@router.post("/transacoes/{transacao_id}/vincular", response_model=TransacaoBancariaOut)
def vincular_comprovante(transacao_id: str, dados: VincularIn, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    """Vincula manualmente um comprovante a uma transação (e concilia)."""
    t = db.get(TransacaoBancaria, transacao_id)
    if not t:
        raise HTTPException(404, "Transação não encontrada.")
    exigir_empresa(db, acesso, t.empresa_id)
    doc = db.get(Documento, dados.documento_id)
    if not doc or doc.empresa_id != t.empresa_id:
        raise HTTPException(404, "Comprovante não encontrado.")
    ocupado = (
        db.query(TransacaoBancaria.id)
        .filter(TransacaoBancaria.documento_id_fk == doc.id, TransacaoBancaria.id != t.id)
        .first()
    )
    if ocupado:
        raise HTTPException(400, "Este comprovante já está vinculado a outra transação.")
    t.documento_id_fk = doc.id
    t.status_conciliacao = StatusConciliacao.CONCILIADO
    db.commit()
    return t


@router.post("/transacoes/{transacao_id}/desfazer", response_model=TransacaoBancariaOut)
def desfazer_conciliacao(transacao_id: str, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    """Rejeita uma sugestão ou desfaz uma conciliação: volta a ficar pendente, sem comprovante."""
    t = db.get(TransacaoBancaria, transacao_id)
    if not t:
        raise HTTPException(404, "Transação não encontrada.")
    exigir_empresa(db, acesso, t.empresa_id)
    t.documento_id_fk = None
    t.status_conciliacao = StatusConciliacao.PENDENTE
    db.commit()
    return t


@router.post("/transacoes/{transacao_id}/aprovar", response_model=TransacaoBancariaOut)
def aprovar_conciliacao(transacao_id: str, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    t = db.get(TransacaoBancaria, transacao_id)
    if not t:
        raise HTTPException(404, "Transação não encontrada.")
    exigir_empresa(db, acesso, t.empresa_id)
    t.status_conciliacao = StatusConciliacao.CONCILIADO
    db.commit()
    return t


def _remover_arquivo(caminho: str | None) -> None:
    import os

    try:
        if caminho and os.path.isfile(caminho):
            os.remove(caminho)
    except OSError:
        pass  # arquivo já inexistente; o registro foi removido do banco


@router.delete("/transacoes", status_code=204)
def limpar_transacoes(empresa_id: str, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    exigir_empresa(db, acesso, empresa_id)
    """Apaga TODAS as transações importadas da empresa (útil após testes)."""
    db.query(TransacaoBancaria).filter_by(empresa_id=empresa_id).delete()
    db.commit()


@router.delete("/documentos", status_code=204)
def limpar_documentos(empresa_id: str, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    exigir_empresa(db, acesso, empresa_id)
    """Apaga TODOS os comprovantes da empresa; transações vinculadas voltam a pendentes."""
    caminhos = {
        d.url_arquivo_local for d in db.query(Documento).filter_by(empresa_id=empresa_id).all()
    }
    db.query(TransacaoBancaria).filter(
        TransacaoBancaria.empresa_id == empresa_id,
        TransacaoBancaria.documento_id_fk.isnot(None),
    ).update(
        {"documento_id_fk": None, "status_conciliacao": StatusConciliacao.PENDENTE},
        synchronize_session=False,
    )
    db.query(Documento).filter_by(empresa_id=empresa_id).delete()
    db.commit()
    for c in caminhos:
        _remover_arquivo(c)


@router.delete("/transacoes/{transacao_id}", status_code=204)
def excluir_transacao(transacao_id: str, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    t = db.get(TransacaoBancaria, transacao_id)
    if not t:
        raise HTTPException(404, "Transação não encontrada.")
    exigir_empresa(db, acesso, t.empresa_id)
    db.delete(t)
    db.commit()


class CategorizarIn(BaseModel):
    categoria_id: str


@router.post("/transacoes/{transacao_id}/categorizar", response_model=TransacaoBancariaOut)
def categorizar_transacao(transacao_id: str, dados: CategorizarIn, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    t = db.get(TransacaoBancaria, transacao_id)
    if not t:
        raise HTTPException(404, "Transação não encontrada.")
    exigir_empresa(db, acesso, t.empresa_id)
    cat = db.get(PlanoDeContas, dados.categoria_id)
    if not cat or cat.empresa_id != t.empresa_id:
        raise HTTPException(404, "Categoria não encontrada.")
    t.categoria_id = dados.categoria_id
    db.commit()
    return t


# ---------- Documentos ----------
@router.get("/documentos", response_model=list[DocumentoOut])
def listar_documentos(
    empresa_id: str,
    tipo_doc: TipoDocumento | None = None,
    status: StatusProcessamento | None = None,
    data_inicio: date | None = None,
    data_fim: date | None = None,
    db: Session = Depends(get_db),
    acesso: Acesso = Depends(acesso_atual),
):
    exigir_empresa(db, acesso, empresa_id)
    q = db.query(Documento).filter_by(empresa_id=empresa_id)
    if tipo_doc:
        q = q.filter(Documento.tipo_doc == tipo_doc)
    if status:
        q = q.filter(Documento.status_processamento == status)
    if data_inicio:
        q = q.filter(Documento.data_emissao >= data_inicio)
    if data_fim:
        q = q.filter(Documento.data_emissao <= data_fim)
    return q.order_by(Documento.criado_em.desc()).limit(500).all()


@router.delete("/documentos/{documento_id}", status_code=204)
def excluir_documento(documento_id: str, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    doc = db.get(Documento, documento_id)
    if not doc:
        raise HTTPException(404, "Documento não encontrado.")
    exigir_empresa(db, acesso, doc.empresa_id)

    # Transações que estavam vinculadas a este documento voltam a ficar pendentes
    vinculadas = db.query(TransacaoBancaria).filter_by(documento_id_fk=documento_id).all()
    for t in vinculadas:
        t.documento_id_fk = None
        t.status_conciliacao = StatusConciliacao.PENDENTE

    caminho = doc.url_arquivo_local
    db.delete(doc)
    db.commit()

    # Um mesmo PDF pode originar vários comprovantes: só apaga o arquivo se
    # nenhum outro documento ainda depender dele.
    if not db.query(Documento.id).filter(Documento.url_arquivo_local == caminho).first():
        _remover_arquivo(caminho)


class TipoDocIn(BaseModel):
    tipo_doc: TipoDocumento


@router.patch("/documentos/{documento_id}", response_model=DocumentoOut)
def reclassificar_documento(documento_id: str, dados: TipoDocIn, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    doc = db.get(Documento, documento_id)
    if not doc:
        raise HTTPException(404, "Documento não encontrado.")
    exigir_empresa(db, acesso, doc.empresa_id)
    doc.tipo_doc = dados.tipo_doc
    db.commit()
    return doc


# ---------- Lançamentos (contas a pagar / receber) ----------
class LancamentoIn(BaseModel):
    tipo: TipoLancamento
    descricao: str
    valor: float
    data_vencimento: date
    categoria_id: str | None = None


class LancamentoOut(LancamentoIn):
    id: str
    status: StatusLancamento
    data_pagamento: date | None

    model_config = {"from_attributes": True}


@router.get("/lancamentos", response_model=list[LancamentoOut])
def listar_lancamentos(
    empresa_id: str,
    tipo: TipoLancamento | None = None,
    status: StatusLancamento | None = None,
    db: Session = Depends(get_db),
    acesso: Acesso = Depends(acesso_atual),
):
    exigir_empresa(db, acesso, empresa_id)
    q = db.query(LancamentoFinanceiro).filter_by(empresa_id=empresa_id)
    if tipo:
        q = q.filter(LancamentoFinanceiro.tipo == tipo)
    if status:
        q = q.filter(LancamentoFinanceiro.status == status)
    return q.order_by(LancamentoFinanceiro.data_vencimento).limit(500).all()


@router.post("/lancamentos", response_model=LancamentoOut)
def criar_lancamento(empresa_id: str, dados: LancamentoIn, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    exigir_empresa(db, acesso, empresa_id)
    if dados.categoria_id:
        cat = db.get(PlanoDeContas, dados.categoria_id)
        if not cat or cat.empresa_id != empresa_id:
            raise HTTPException(404, "Categoria não encontrada.")
    if dados.valor <= 0:
        raise HTTPException(400, "O valor deve ser maior que zero.")
    lanc = LancamentoFinanceiro(empresa_id=empresa_id, **dados.model_dump())
    db.add(lanc)
    db.commit()
    db.refresh(lanc)
    return lanc


@router.post("/lancamentos/{lancamento_id}/baixar", response_model=LancamentoOut)
def baixar_lancamento(lancamento_id: str, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    lanc = db.get(LancamentoFinanceiro, lancamento_id)
    if not lanc:
        raise HTTPException(404, "Lançamento não encontrado.")
    exigir_empresa(db, acesso, lanc.empresa_id)
    lanc.status = StatusLancamento.PAGO
    lanc.data_pagamento = date.today()
    db.commit()
    return lanc


@router.delete("/lancamentos/{lancamento_id}", status_code=204)
def excluir_lancamento(lancamento_id: str, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    lanc = db.get(LancamentoFinanceiro, lancamento_id)
    if not lanc:
        raise HTTPException(404, "Lançamento não encontrado.")
    exigir_empresa(db, acesso, lanc.empresa_id)
    db.delete(lanc)
    db.commit()


# ---------- Dashboard ----------
@router.get("/dashboard")
def dashboard(empresa_id: str, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    exigir_empresa(db, acesso, empresa_id)
    hoje = date.today()
    limite = hoje + timedelta(days=30)

    entradas = db.query(func.coalesce(func.sum(TransacaoBancaria.valor), 0)).filter(
        TransacaoBancaria.empresa_id == empresa_id, TransacaoBancaria.tipo == TipoTransacao.ENTRADA
    ).scalar()
    saidas = db.query(func.coalesce(func.sum(TransacaoBancaria.valor), 0)).filter(
        TransacaoBancaria.empresa_id == empresa_id, TransacaoBancaria.tipo == TipoTransacao.SAIDA
    ).scalar()

    def soma_lanc(tipo: TipoLancamento) -> float:
        return float(
            db.query(func.coalesce(func.sum(LancamentoFinanceiro.valor), 0))
            .filter(
                LancamentoFinanceiro.empresa_id == empresa_id,
                LancamentoFinanceiro.tipo == tipo,
                LancamentoFinanceiro.status == StatusLancamento.PENDENTE,
                LancamentoFinanceiro.data_vencimento <= limite,
            )
            .scalar()
        )

    pendencias = db.query(func.count(TransacaoBancaria.id)).filter(
        TransacaoBancaria.empresa_id == empresa_id,
        TransacaoBancaria.status_conciliacao.in_(
            [StatusConciliacao.PENDENTE, StatusConciliacao.SUGESTAO]
        ),
    ).scalar()

    vencidos = db.query(func.count(LancamentoFinanceiro.id)).filter(
        LancamentoFinanceiro.empresa_id == empresa_id,
        LancamentoFinanceiro.status == StatusLancamento.PENDENTE,
        LancamentoFinanceiro.data_vencimento < hoje,
    ).scalar()

    docs_erro = db.query(func.count(Documento.id)).filter(
        Documento.empresa_id == empresa_id,
        Documento.status_processamento == StatusProcessamento.ERRO,
    ).scalar()

    return {
        "saldo": float(entradas) - float(saidas),
        "a_receber_30d": soma_lanc(TipoLancamento.RECEBER),
        "a_pagar_30d": soma_lanc(TipoLancamento.PAGAR),
        "pendencias_conciliacao": pendencias,
        "lancamentos_vencidos": vencidos,
        "documentos_com_erro": docs_erro,
    }
