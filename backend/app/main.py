import os

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.database import engine
from app.models import Base
from app.routers import auth, cadastros, comprovantes, conciliacao, extratos, financeiro, relatorios
from app.seguranca import acesso_protegido, exigir_acesso

# Cria as tabelas automaticamente no primeiro boot (equivale às migrations SQL).
Base.metadata.create_all(bind=engine)

# create_all não altera tabelas já existentes: garante a coluna adicionada depois.
try:
    with engine.begin() as _conn:
        _conn.execute(text('ALTER TABLE "Documentos" ADD COLUMN IF NOT EXISTS descricao VARCHAR(500)'))
except Exception as _e:  # noqa: BLE001
    print(f"Aviso: não foi possível atualizar a tabela Documentos: {_e}")

# Dono da empresa (isolamento entre clientes) — a tabela Usuarios já foi criada acima.
try:
    with engine.begin() as _conn:
        _conn.execute(
            text('ALTER TABLE "Empresas" ADD COLUMN IF NOT EXISTS usuario_id UUID REFERENCES "Usuarios"(id) ON DELETE SET NULL')
        )
        _conn.execute(text('CREATE INDEX IF NOT EXISTS ix_empresas_usuario_id ON "Empresas"(usuario_id)'))
except Exception as _e:  # noqa: BLE001
    print(f"Aviso: não foi possível atualizar a tabela Empresas: {_e}")

app = FastAPI(
    title="API de Conciliação Bancária",
    description="Upload de extratos (OFX/PDF), OCR de comprovantes e conciliação automática.",
    version="2.0.0",
    # Com acesso protegido (produção), esconde a documentação pública da API.
    docs_url=None if acesso_protegido() else "/docs",
    redoc_url=None,
    openapi_url=None if acesso_protegido() else "/openapi.json",
)

# CORS_ORIGINS="https://seu-site.netlify.app" restringe quem pode chamar a API.
# Sem a variável, aceita qualquer origem (bom só para testes).
_origens = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origens,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)  # público: status e login
app.include_router(auth.admin)  # painel do administrador (protegido por exigir_admin)
for _modulo in (extratos, comprovantes, conciliacao, cadastros, financeiro, relatorios):
    app.include_router(_modulo.router, dependencies=[Depends(exigir_acesso)])


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Banco de dados indisponível.")
    return {"status": "ok", "banco": "ok"}
