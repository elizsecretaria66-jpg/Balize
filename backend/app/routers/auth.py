import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Empresa, Usuario
from app.seguranca import (
    Acesso,
    acesso_atual,
    admin_configurado,
    acesso_protegido,
    credenciais_admin_corretas,
    criar_token,
    exigir_admin,
    gerar_hash_senha,
    hash_falso,
    normalizar_email,
    senha_correta,
    verificar_senha,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

SENHA_MINIMA = 8

# ---- Proteção contra tentativas repetidas de adivinhar senha (em memória) ----
JANELA_SEGUNDOS = 15 * 60
MAX_FALHAS_POR_EMAIL = 8
MAX_FALHAS_POR_IP = 30
_falhas: dict[str, list[float]] = {}


def _recentes(chave: str) -> list[float]:
    agora = time.time()
    lista = [t for t in _falhas.get(chave, []) if agora - t < JANELA_SEGUNDOS]
    if lista:
        _falhas[chave] = lista
    else:
        _falhas.pop(chave, None)
    return lista


def _ip(request: Request) -> str:
    enc = request.headers.get("x-forwarded-for", "")
    return enc.split(",")[0].strip() or (request.client.host if request.client else "?")


def _bloqueado(email: str, ip: str) -> bool:
    return len(_recentes(f"e:{email}")) >= MAX_FALHAS_POR_EMAIL or len(_recentes(f"i:{ip}")) >= MAX_FALHAS_POR_IP


def _registrar_falha(email: str, ip: str) -> None:
    agora = time.time()
    _falhas.setdefault(f"e:{email}", []).append(agora)
    _falhas.setdefault(f"i:{ip}", []).append(agora)


def _limpar_falhas(email: str) -> None:
    _falhas.pop(f"e:{email}", None)


class LoginIn(BaseModel):
    senha: str
    email: str | None = None


@router.get("/status")
def status():
    """Público: informa ao site se precisa mostrar a tela de login."""
    return {"protegido": acesso_protegido()}


@router.post("/login")
def login(dados: LoginIn, request: Request, db: Session = Depends(get_db)):
    if not acesso_protegido():
        return {"token": "", "papel": "admin", "nome": ""}  # acesso aberto: não há o que autenticar

    email = normalizar_email(dados.email or "")
    ip = _ip(request)
    if _bloqueado(email, ip):
        raise HTTPException(status_code=429, detail="Muitas tentativas. Aguarde alguns minutos e tente de novo.")

    # Sem e-mail: senha única antiga. Só vale enquanto o administrador NÃO estiver configurado
    # (quando há clientes, ela daria acesso a tudo, então é desligada).
    if not email:
        if admin_configurado() or not senha_correta(dados.senha):
            _registrar_falha(email, ip)
            time.sleep(1)
            raise HTTPException(status_code=401, detail="E-mail ou senha incorretos.")
        return {"token": criar_token(), "papel": "legado", "nome": ""}

    # Administrador (credenciais nas variáveis de ambiente)
    if credenciais_admin_corretas(email, dados.senha):
        _limpar_falhas(email)
        return {"token": criar_token(papel="admin", sub="admin"), "papel": "admin", "nome": "Administrador"}

    # Cliente cadastrado
    usuario = db.query(Usuario).filter(Usuario.email == email).first()
    ok = verificar_senha(dados.senha, usuario.senha_hash if usuario else hash_falso())
    if not usuario or not ok or not usuario.ativo:
        _registrar_falha(email, ip)
        time.sleep(1)  # atrasa tentativas repetidas de adivinhar a senha
        raise HTTPException(status_code=401, detail="E-mail ou senha incorretos.")
    _limpar_falhas(email)
    usuario.ultimo_acesso = datetime.now(timezone.utc)
    db.commit()
    return {"token": criar_token(papel="cliente", sub=usuario.id), "papel": "cliente", "nome": usuario.nome}


class TrocarSenhaIn(BaseModel):
    senha_atual: str
    nova_senha: str


@router.post("/trocar-senha", status_code=204)
def trocar_senha(dados: TrocarSenhaIn, db: Session = Depends(get_db), acesso: Acesso = Depends(acesso_atual)):
    """Cliente troca a própria senha (precisa informar a atual)."""
    if acesso.papel != "cliente":
        raise HTTPException(403, "Somente clientes trocam a senha por aqui.")
    u = db.get(Usuario, acesso.sub)
    if not u or not verificar_senha(dados.senha_atual, u.senha_hash):
        time.sleep(1)
        raise HTTPException(400, "Senha atual incorreta.")
    if len(dados.nova_senha) < SENHA_MINIMA:
        raise HTTPException(400, f"A nova senha precisa ter pelo menos {SENHA_MINIMA} caracteres.")
    u.senha_hash = gerar_hash_senha(dados.nova_senha)
    db.commit()


# ---------- Painel administrativo (só o administrador) ----------
admin = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(exigir_admin)])


class UsuarioIn(BaseModel):
    nome: str
    email: str
    senha: str
    telefone: str | None = None
    documento: str | None = None
    observacoes: str | None = None


class UsuarioEdicao(BaseModel):
    nome: str | None = None
    email: str | None = None
    telefone: str | None = None
    documento: str | None = None
    observacoes: str | None = None
    ativo: bool | None = None
    nova_senha: str | None = None


class UsuarioOut(BaseModel):
    id: str
    nome: str
    email: str
    telefone: str | None = None
    documento: str | None = None
    observacoes: str | None = None
    ativo: bool
    criado_em: datetime | None = None
    ultimo_acesso: datetime | None = None

    model_config = {"from_attributes": True}


def _validar_email(email: str) -> str:
    email = normalizar_email(email)
    if "@" not in email or "." not in email.split("@")[-1] or " " in email:
        raise HTTPException(400, "E-mail inválido.")
    return email


def _validar_senha(senha: str) -> str:
    if len(senha) < SENHA_MINIMA:
        raise HTTPException(400, f"A senha precisa ter pelo menos {SENHA_MINIMA} caracteres.")
    return senha


@admin.get("/usuarios", response_model=list[UsuarioOut])
def listar_usuarios(db: Session = Depends(get_db)):
    return db.query(Usuario).order_by(Usuario.criado_em.desc()).all()


@admin.post("/usuarios", response_model=UsuarioOut)
def criar_usuario(dados: UsuarioIn, db: Session = Depends(get_db)):
    nome = dados.nome.strip()
    if not nome:
        raise HTTPException(400, "Informe o nome do cliente.")
    email = _validar_email(dados.email)
    if db.query(Usuario).filter(Usuario.email == email).first():
        raise HTTPException(400, "Já existe um cliente com esse e-mail.")
    u = Usuario(
        nome=nome,
        email=email,
        senha_hash=gerar_hash_senha(_validar_senha(dados.senha)),
        telefone=(dados.telefone or "").strip() or None,
        documento=(dados.documento or "").strip() or None,
        observacoes=(dados.observacoes or "").strip() or None,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


@admin.patch("/usuarios/{usuario_id}", response_model=UsuarioOut)
def editar_usuario(usuario_id: str, dados: UsuarioEdicao, db: Session = Depends(get_db)):
    u = db.get(Usuario, usuario_id)
    if not u:
        raise HTTPException(404, "Cliente não encontrado.")
    if dados.nome is not None:
        if not dados.nome.strip():
            raise HTTPException(400, "Informe o nome do cliente.")
        u.nome = dados.nome.strip()
    if dados.email is not None:
        email = _validar_email(dados.email)
        outro = db.query(Usuario).filter(Usuario.email == email, Usuario.id != u.id).first()
        if outro:
            raise HTTPException(400, "Já existe um cliente com esse e-mail.")
        u.email = email
    for campo in ("telefone", "documento", "observacoes"):
        valor = getattr(dados, campo)
        if valor is not None:
            setattr(u, campo, valor.strip() or None)
    if dados.ativo is not None:
        u.ativo = dados.ativo
    if dados.nova_senha:
        u.senha_hash = gerar_hash_senha(_validar_senha(dados.nova_senha))
    db.commit()
    db.refresh(u)
    return u


@admin.delete("/usuarios/{usuario_id}", status_code=204)
def excluir_usuario(usuario_id: str, db: Session = Depends(get_db)):
    u = db.get(Usuario, usuario_id)
    if not u:
        raise HTTPException(404, "Cliente não encontrado.")
    db.delete(u)
    db.commit()


class EmpresaAdminOut(BaseModel):
    id: str
    nome: str
    cnpj: str
    usuario_id: str | None = None

    model_config = {"from_attributes": True}


class EmpresaDono(BaseModel):
    usuario_id: str | None = None


@admin.get("/empresas", response_model=list[EmpresaAdminOut])
def listar_empresas_admin(db: Session = Depends(get_db)):
    return db.query(Empresa).order_by(Empresa.nome).all()


@admin.patch("/empresas/{empresa_id}", response_model=EmpresaAdminOut)
def definir_dono_da_empresa(empresa_id: str, dados: EmpresaDono, db: Session = Depends(get_db)):
    """Liga uma empresa a um cliente (ou deixa sem dono: só o administrador enxerga)."""
    empresa = db.get(Empresa, empresa_id)
    if not empresa:
        raise HTTPException(404, "Empresa não encontrada.")
    if dados.usuario_id and not db.get(Usuario, dados.usuario_id):
        raise HTTPException(404, "Cliente não encontrado.")
    empresa.usuario_id = dados.usuario_id or None
    db.commit()
    db.refresh(empresa)
    return empresa
