from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import DocumentoOut, UploadComprovanteResponse
from app.seguranca import Acesso, acesso_atual, exigir_empresa
from app.services.ocr_service import processar_comprovante

MAX_BYTES = 15 * 1024 * 1024

router = APIRouter(prefix="/api/v1/comprovantes", tags=["comprovantes"])


@router.post("/upload", response_model=UploadComprovanteResponse)
async def upload_comprovante(
    empresa_id: str,
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    acesso: Acesso = Depends(acesso_atual),
):
    exigir_empresa(db, acesso, empresa_id)
    nome = arquivo.filename or ""
    if not nome.lower().endswith((".pdf", ".png", ".jpg", ".jpeg")):
        raise HTTPException(status_code=400, detail="Formato não suportado. Envie PDF, PNG ou JPG.")

    conteudo = await arquivo.read()
    if not conteudo:
        raise HTTPException(status_code=400, detail="Arquivo vazio.")
    if len(conteudo) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Arquivo muito grande (máximo 15 MB).")

    try:
        r = processar_comprovante(conteudo, nome, empresa_id, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=422, detail=str(e))

    return UploadComprovanteResponse(
        lidos=r["lidos"],
        duplicados_ignorados=r["duplicados_ignorados"],
        erros=r["erros"],
        documentos=[DocumentoOut.model_validate(d) for d in r["documentos"]],
    )
