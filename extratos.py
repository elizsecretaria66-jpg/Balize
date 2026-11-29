from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import UploadExtratoResponse
from app.seguranca import Acesso, acesso_atual, exigir_empresa
from app.services.ofx_service import processar_ofx
from app.services.pdf_extrato_service import processar_pdf_extrato

MAX_BYTES = 15 * 1024 * 1024

router = APIRouter(prefix="/api/v1/extratos", tags=["extratos"])


@router.post("/upload", response_model=UploadExtratoResponse)
async def upload_extrato(
    empresa_id: str,
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    acesso: Acesso = Depends(acesso_atual),
):
    exigir_empresa(db, acesso, empresa_id)
    nome = (arquivo.filename or "").lower()

    if not nome.endswith((".ofx", ".pdf")):
        raise HTTPException(
            status_code=400,
            detail="Formato não suportado. Envie um arquivo .ofx ou .pdf.",
        )

    try:
        conteudo = await arquivo.read()
    except Exception:
        raise HTTPException(status_code=400, detail="Não foi possível ler o arquivo enviado.")

    if not conteudo:
        raise HTTPException(status_code=400, detail="Arquivo vazio.")
    if len(conteudo) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Arquivo muito grande (máximo 15 MB).")

    if nome.endswith(".ofx"):
        resultado = processar_ofx(conteudo, empresa_id, db)
    else:
        resultado = processar_pdf_extrato(conteudo, empresa_id, db)

    return UploadExtratoResponse(
        processados=resultado["processados"],
        duplicados_ignorados=resultado["duplicados_ignorados"],
        erros=resultado["erros"],
    )
