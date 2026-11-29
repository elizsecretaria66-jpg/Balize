"""
Proteção de acesso por senha única (opcional).

- Se a variável de ambiente SENHA_DE_ACESSO NÃO estiver definida, a API continua
  aberta (comportamento atual).
- Se estiver definida, todas as rotas (exceto /health e /api/v1/auth/*) exigem o
  cabeçalho `Authorization: Bearer <token>`, obtido em POST /api/v1/auth/login.

O token é assinado com HMAC-SHA256 e expira. Como a chave de assinatura deriva da
própria senha, trocar a senha derruba todas as sessões abertas.
Usa só a biblioteca padrão do Python (nenhuma dependência nova).

Acesso por usuário (e-mail + senha):
- ADMIN_EMAIL + ADMIN_SENHA definem o login do administrador (só o dono do sistema).
- O administrador cadastra os clientes (e-mail e senha de cada um) no painel /admin.
- Senhas de clientes ficam guardadas só como hash (scrypt com sal), nunca em texto puro.
- O token carrega o papel ("admin", "cliente" ou "legado") e é assinado: não dá para forjar.
"""

import base64
import hashlib
import hmac
import os
import time

from fastapi import Header, HTTPException

VALIDADE_PADRAO_SEGUNDOS = 12 * 60 * 60  # 12 horas


def _senha() -> str:
    # Chave de assinatura: a senha única antiga ou, se não houver, a senha do administrador.
    return os.getenv("SENHA_DE_ACESSO", "") or os.getenv("ADMIN_SENHA", "")


def acesso_protegido() -> bool:
    return bool(_senha())


# ---------- Administrador e senhas de usuários ----------
def admin_configurado() -> bool:
    return bool(os.getenv("ADMIN_EMAIL", "").strip() and os.getenv("ADMIN_SENHA", ""))


def normalizar_email(email: str) -> str:
    return (email or "").strip().lower()


def credenciais_admin_corretas(email: str, senha: str) -> bool:
    if not admin_configurado():
        return False
    ok_email = hmac.compare_digest(normalizar_email(email).encode(), normalizar_email(os.getenv("ADMIN_EMAIL", "")).encode())
    ok_senha = hmac.compare_digest((senha or "").encode(), os.getenv("ADMIN_SENHA", "").encode())
    return ok_email and ok_senha


_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def gerar_hash_senha(senha: str) -> str:
    sal = os.urandom(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, dklen=32, **_SCRYPT)
    return f"scrypt${_b64(sal)}${_b64(h)}"


def verificar_senha(senha: str, hash_guardado: str) -> bool:
    try:
        tipo, sal_b64, h_b64 = hash_guardado.split("$")
        if tipo != "scrypt":
            return False
        h = hashlib.scrypt(senha.encode(), salt=_desb64(sal_b64), dklen=32, **_SCRYPT)
        return hmac.compare_digest(h, _desb64(h_b64))
    except Exception:  # hash malformado
        return False


# Hash de mentira: gasta o mesmo tempo quando o e-mail não existe (evita descobrir e-mails cadastrados).
_hash_falso: str | None = None


def hash_falso() -> str:
    global _hash_falso
    if _hash_falso is None:
        _hash_falso = gerar_hash_senha("senha-inexistente")
    return _hash_falso


def _chave() -> bytes:
    extra = os.getenv("CHAVE_SECRETA", "")
    return hashlib.sha256(f"balize|{extra}|{_senha()}".encode()).digest()


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode().rstrip("=")


def _desb64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def senha_correta(tentativa: str) -> bool:
    return hmac.compare_digest(tentativa.encode(), _senha().encode())


def criar_token(validade_segundos: int = VALIDADE_PADRAO_SEGUNDOS, papel: str = "legado", sub: str = "") -> str:
    texto = str(int(time.time()) + validade_segundos)
    if papel != "legado":
        texto += f"|{papel}|{sub}"
    corpo = texto.encode()
    assinatura = hmac.new(_chave(), corpo, hashlib.sha256).digest()
    return f"{_b64(corpo)}.{_b64(assinatura)}"


def dados_do_token(token: str) -> dict | None:
    """Devolve {"papel", "sub"} se o token for autêntico e não expirou; senão None."""
    try:
        corpo_b64, assinatura_b64 = token.split(".", 1)
        corpo = _desb64(corpo_b64)
        esperado = hmac.new(_chave(), corpo, hashlib.sha256).digest()
        if not hmac.compare_digest(_desb64(assinatura_b64), esperado):
            return None
        partes = corpo.decode().split("|")
        if int(partes[0]) <= time.time():
            return None
        return {"papel": partes[1] if len(partes) > 1 else "legado", "sub": partes[2] if len(partes) > 2 else ""}
    except Exception:  # token malformado
        return None


def token_valido(token: str) -> bool:
    return dados_do_token(token) is not None


def _usuario_ativo(usuario_id: str) -> bool:
    """Cliente desativado/excluído pelo administrador perde o acesso na hora, mesmo com token válido."""
    from app.database import SessionLocal
    from app.models import Usuario

    db = SessionLocal()
    try:
        u = db.get(Usuario, usuario_id)
        return bool(u and u.ativo)
    finally:
        db.close()


def exigir_acesso(authorization: str | None = Header(default=None)) -> None:
    """Dependência do FastAPI: barra a requisição se o acesso estiver protegido."""
    if not acesso_protegido():
        return
    dados = dados_do_token(authorization[7:]) if authorization and authorization.startswith("Bearer ") else None
    if dados is None:
        raise HTTPException(status_code=401, detail="Acesso não autorizado. Faça login.")
    if dados["papel"] == "cliente" and not _usuario_ativo(dados["sub"]):
        raise HTTPException(status_code=401, detail="Acesso não autorizado. Faça login.")


def exigir_admin(authorization: str | None = Header(default=None)) -> None:
    """Dependência do FastAPI: só o administrador passa (nunca fica aberto, mesmo sem senha configurada)."""
    dados = dados_do_token(authorization[7:]) if authorization and authorization.startswith("Bearer ") else None
    if not admin_configurado() or dados is None or dados["papel"] != "admin":
        raise HTTPException(status_code=403, detail="Área restrita ao administrador.")


# ---------- Isolamento entre clientes ----------
class Acesso:
    """Quem está fazendo a requisição. `todos=True` enxerga todas as empresas (administrador, senha única antiga
    ou acesso aberto); cliente só enxerga as empresas que são dele."""

    def __init__(self, papel: str, sub: str, todos: bool):
        self.papel, self.sub, self.todos = papel, sub, todos


def acesso_atual(authorization: str | None = Header(default=None)) -> Acesso:
    if not acesso_protegido():
        return Acesso("aberto", "", True)
    dados = dados_do_token(authorization[7:]) if authorization and authorization.startswith("Bearer ") else None
    if dados is None:
        raise HTTPException(status_code=401, detail="Acesso não autorizado. Faça login.")
    if dados["papel"] == "cliente":
        if not _usuario_ativo(dados["sub"]):
            raise HTTPException(status_code=401, detail="Acesso não autorizado. Faça login.")
        return Acesso("cliente", dados["sub"], False)
    return Acesso(dados["papel"], dados["sub"], True)


def exigir_empresa(db, acesso: Acesso, empresa_id: str):
    """Devolve a empresa se o usuário puder acessá-la. Qualquer outra situação vira 404 (não revela que existe)."""
    from app.models import Empresa

    empresa = db.get(Empresa, empresa_id)
    if not empresa or (not acesso.todos and empresa.usuario_id != acesso.sub):
        raise HTTPException(status_code=404, detail="Empresa não encontrada.")
    return empresa


def ids_de_empresas_do_usuario(db, acesso: Acesso) -> list[str] | None:
    """None = sem restrição (vê tudo)."""
    from app.models import Empresa

    if acesso.todos:
        return None
    return [e.id for e in db.query(Empresa.id).filter(Empresa.usuario_id == acesso.sub).all()]
