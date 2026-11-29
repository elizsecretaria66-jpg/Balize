"""Isolamento entre clientes: um cliente nunca enxerga nem altera dados de outro.

Usa SQLite em memória (sem Postgres). Também audita TODAS as rotas: toda rota que mexe em dados
precisa chamar `exigir_empresa` — se alguém criar uma rota nova sem a verificação, este teste falha.
"""

import inspect
import os
import unittest
from datetime import date
from unittest import mock

try:
    from fastapi import Depends, FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    ENV = {
        "ADMIN_EMAIL": "dono@balize.com",
        "ADMIN_SENHA": "senha-do-dono-123",
        "CHAVE_SECRETA": "x" * 32,
        "DATABASE_URL": "postgresql://x:x@localhost/x",
    }
    DEPS = True
except ModuleNotFoundError:  # pragma: no cover
    DEPS = False

# rotas que não precisam verificar empresa (públicas, ou só do administrador / do próprio usuário)
SEM_EMPRESA = {"status", "login", "trocar_senha", "health", "health_db", "listar_empresas", "criar_empresa"}


@unittest.skipUnless(DEPS, "dependências não instaladas")
class TestIsolamento(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, ENV)
        cls.env.start()
        import app.database as D

        cls.eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        D.engine = cls.eng
        D.SessionLocal = sessionmaker(bind=cls.eng)
        from app.models import Base

        Base.metadata.create_all(cls.eng)

        from app.routers import auth, cadastros, comprovantes, conciliacao, extratos, financeiro, relatorios
        from app.seguranca import exigir_acesso

        app = FastAPI()

        def get_db():
            db = D.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[D.get_db] = get_db
        app.include_router(auth.router)
        app.include_router(auth.admin)
        for m in (extratos, comprovantes, conciliacao, cadastros, financeiro, relatorios):
            app.include_router(m.router, dependencies=[Depends(exigir_acesso)])
        cls.app = app
        cls.c = TestClient(app)
        cls.sleep = mock.patch("time.sleep", lambda *_: None)
        cls.sleep.start()

        adm = cls.c.post("/api/v1/auth/login", json={"email": "dono@balize.com", "senha": ENV["ADMIN_SENHA"]}).json()
        cls.H_ADM = {"Authorization": "Bearer " + adm["token"]}
        cls.H = {}
        for nome in ("ana", "bia"):
            r = cls.c.post("/api/v1/admin/usuarios", json={"nome": nome, "email": f"{nome}@x.com", "senha": "senhaforte1"}, headers=cls.H_ADM)
            assert r.status_code == 200, r.text
            tk = cls.c.post("/api/v1/auth/login", json={"email": f"{nome}@x.com", "senha": "senhaforte1"}).json()["token"]
            cls.H[nome] = {"Authorization": "Bearer " + tk}
        # cada cliente cria a sua empresa e dados
        cls.emp = {}
        cls.dados = {}
        for i, nome in enumerate(("ana", "bia")):
            e = cls.c.post("/api/v1/empresas", json={"nome": f"Empresa {nome}", "cnpj": f"0{i}.000.000/0001-00"}, headers=cls.H[nome]).json()
            cls.emp[nome] = e["id"]
            cat = cls.c.post(f"/api/v1/plano-de-contas?empresa_id={e['id']}", json={"codigo": "1", "nome_categoria": "Vendas", "tipo": "RECEITA"}, headers=cls.H[nome]).json()
            lanc = cls.c.post(f"/api/v1/lancamentos?empresa_id={e['id']}", json={"tipo": "PAGAR", "descricao": f"conta {nome}", "valor": 10, "data_vencimento": str(date.today())}, headers=cls.H[nome]).json()
            cls.dados[nome] = {"cat": cat["id"], "lanc": lanc["id"]}

    @classmethod
    def tearDownClass(cls):
        cls.sleep.stop()
        cls.env.stop()

    def test_cliente_so_lista_as_proprias_empresas(self):
        r = self.c.get("/api/v1/empresas", headers=self.H["ana"]).json()
        self.assertEqual([e["id"] for e in r], [self.emp["ana"]])

    def test_cliente_nao_acessa_empresa_de_outro_por_nenhuma_rota(self):
        alvo = self.emp["bia"]
        h = self.H["ana"]
        leituras = [
            f"/api/v1/plano-de-contas?empresa_id={alvo}",
            f"/api/v1/regras?empresa_id={alvo}",
            f"/api/v1/transacoes?empresa_id={alvo}",
            f"/api/v1/documentos?empresa_id={alvo}",
            f"/api/v1/lancamentos?empresa_id={alvo}",
            f"/api/v1/dashboard?empresa_id={alvo}",
            f"/api/v1/relatorios/dre?empresa_id={alvo}",
            f"/api/v1/relatorios/dfc?empresa_id={alvo}",
        ]
        for url in leituras:
            self.assertEqual(self.c.get(url, headers=h).status_code, 404, url)
        escritas = [
            ("post", f"/api/v1/lancamentos?empresa_id={alvo}", {"tipo": "PAGAR", "descricao": "x", "valor": 1, "data_vencimento": str(date.today())}),
            ("post", f"/api/v1/plano-de-contas?empresa_id={alvo}", {"codigo": "9", "nome_categoria": "x", "tipo": "RECEITA"}),
            ("post", f"/api/v1/empresas/{alvo}/plano-padrao", None),
            ("post", f"/api/v1/conciliacao/processar-empresa/{alvo}", None),
            ("put", f"/api/v1/empresas/{alvo}", {"nome": "invadida", "cnpj": "99"}),
            ("delete", f"/api/v1/transacoes?empresa_id={alvo}", None),
            ("delete", f"/api/v1/documentos?empresa_id={alvo}", None),
        ]
        for metodo, url, corpo in escritas:
            r = getattr(self.c, metodo)(url, headers=h, **({"json": corpo} if corpo is not None else {}))
            self.assertEqual(r.status_code, 404, f"{metodo} {url}")

    def test_cliente_nao_mexe_em_objetos_de_outro_pelo_id(self):
        h = self.H["ana"]
        d = self.dados["bia"]
        self.assertEqual(self.c.post(f"/api/v1/lancamentos/{d['lanc']}/baixar", headers=h).status_code, 404)
        self.assertEqual(self.c.delete(f"/api/v1/lancamentos/{d['lanc']}", headers=h).status_code, 404)
        self.assertEqual(self.c.delete(f"/api/v1/plano-de-contas/{d['cat']}", headers=h).status_code, 404)
        # e nada foi alterado
        lista = self.c.get(f"/api/v1/lancamentos?empresa_id={self.emp['bia']}", headers=self.H["bia"]).json()
        self.assertEqual(len(lista), 1)
        self.assertEqual(lista[0]["status"], "PENDENTE")

    def test_nao_usa_categoria_de_outra_empresa(self):
        # Ana tenta criar lançamento e regra na empresa DELA apontando para a categoria da Bia
        cat_bia = self.dados["bia"]["cat"]
        r = self.c.post(
            f"/api/v1/lancamentos?empresa_id={self.emp['ana']}",
            json={"tipo": "PAGAR", "descricao": "x", "valor": 1, "data_vencimento": str(date.today()), "categoria_id": cat_bia},
            headers=self.H["ana"],
        )
        self.assertEqual(r.status_code, 404)
        r = self.c.post(f"/api/v1/regras?empresa_id={self.emp['ana']}", json={"palavra_chave": "x", "categoria_id_fk": cat_bia}, headers=self.H["ana"])
        self.assertEqual(r.status_code, 404)

    def test_administrador_enxerga_todas(self):
        r = self.c.get("/api/v1/empresas", headers=self.H_ADM).json()
        self.assertTrue(set(self.emp.values()) <= {e["id"] for e in r})

    def test_sem_token_nada_funciona(self):
        self.assertEqual(self.c.get("/api/v1/empresas").status_code, 401)
        self.assertEqual(self.c.get(f"/api/v1/dashboard?empresa_id={self.emp['ana']}").status_code, 401)

    def test_cliente_nao_acessa_admin_nem_se_atribui_empresa(self):
        h = self.H["ana"]
        self.assertEqual(self.c.get("/api/v1/admin/usuarios", headers=h).status_code, 403)
        self.assertEqual(self.c.get("/api/v1/admin/empresas", headers=h).status_code, 403)
        r = self.c.patch(f"/api/v1/admin/empresas/{self.emp['bia']}", json={"usuario_id": None}, headers=h)
        self.assertEqual(r.status_code, 403)

    def test_admin_liga_empresa_a_cliente(self):
        # usa um cliente só deste teste para não alterar os dados dos demais
        r = self.c.post("/api/v1/admin/usuarios", json={"nome": "caio", "email": "caio@x.com", "senha": "senhaforte1"}, headers=self.H_ADM)
        uid = r.json()["id"]
        tk = self.c.post("/api/v1/auth/login", json={"email": "caio@x.com", "senha": "senhaforte1"}).json()["token"]
        hc = {"Authorization": "Bearer " + tk}
        e = self.c.post("/api/v1/empresas", json={"nome": "Sem dono", "cnpj": "55.555.555/0001-55"}, headers=self.H_ADM).json()
        self.assertEqual(self.c.get(f"/api/v1/dashboard?empresa_id={e['id']}", headers=hc).status_code, 404)
        self.assertEqual(self.c.patch(f"/api/v1/admin/empresas/{e['id']}", json={"usuario_id": uid}, headers=self.H_ADM).status_code, 200)
        self.assertEqual(self.c.get(f"/api/v1/dashboard?empresa_id={e['id']}", headers=hc).status_code, 200)
        self.assertEqual(self.c.get(f"/api/v1/dashboard?empresa_id={e['id']}", headers=self.H["ana"]).status_code, 404)

    def test_excluir_cliente_nao_apaga_nem_expoe_a_empresa(self):
        r = self.c.post("/api/v1/admin/usuarios", json={"nome": "duda", "email": "duda@x.com", "senha": "senhaforte1"}, headers=self.H_ADM)
        uid = r.json()["id"]
        tk = self.c.post("/api/v1/auth/login", json={"email": "duda@x.com", "senha": "senhaforte1"}).json()["token"]
        hd = {"Authorization": "Bearer " + tk}
        e = self.c.post("/api/v1/empresas", json={"nome": "Duda SA", "cnpj": "66.666.666/0001-66"}, headers=hd).json()
        self.assertEqual(self.c.delete(f"/api/v1/admin/usuarios/{uid}", headers=self.H_ADM).status_code, 204)
        self.assertEqual(self.c.get(f"/api/v1/dashboard?empresa_id={e['id']}", headers=hd).status_code, 401)
        self.assertEqual(self.c.get(f"/api/v1/dashboard?empresa_id={e['id']}", headers=self.H["ana"]).status_code, 404)

    def test_trocar_senha(self):
        h = self.H["bia"]
        self.assertEqual(self.c.post("/api/v1/auth/trocar-senha", json={"senha_atual": "errada", "nova_senha": "novasenha99"}, headers=h).status_code, 400)
        self.assertEqual(self.c.post("/api/v1/auth/trocar-senha", json={"senha_atual": "senhaforte1", "nova_senha": "curta"}, headers=h).status_code, 400)
        self.assertEqual(self.c.post("/api/v1/auth/trocar-senha", json={"senha_atual": "senhaforte1", "nova_senha": "novasenha99"}, headers=h).status_code, 204)
        self.assertEqual(self.c.post("/api/v1/auth/login", json={"email": "bia@x.com", "senha": "novasenha99"}).status_code, 200)
        self.assertEqual(self.c.post("/api/v1/auth/login", json={"email": "bia@x.com", "senha": "senhaforte1"}).status_code, 401)

    def test_bloqueia_apos_muitas_tentativas(self):
        from app.routers import auth

        auth._falhas.clear()
        for _ in range(auth.MAX_FALHAS_POR_EMAIL):
            self.assertEqual(self.c.post("/api/v1/auth/login", json={"email": "ana@x.com", "senha": "errada123"}).status_code, 401)
        # agora até a senha certa é barrada por um tempo
        self.assertEqual(self.c.post("/api/v1/auth/login", json={"email": "ana@x.com", "senha": "senhaforte1"}).status_code, 429)
        auth._falhas.clear()

    def test_senha_unica_antiga_desligada_quando_ha_admin(self):
        self.assertEqual(self.c.post("/api/v1/auth/login", json={"senha": "senha-do-dono-123"}).status_code, 401)

    def test_auditoria_toda_rota_de_dados_verifica_a_empresa(self):
        faltando = []
        for rota in self.app.routes:
            fn = getattr(rota, "endpoint", None)
            if fn is None or rota.path.startswith("/api/v1/admin") or rota.path.startswith("/api/v1/auth"):
                continue
            if fn.__name__ in SEM_EMPRESA or rota.path.startswith(("/openapi", "/docs", "/redoc")):
                continue
            if "exigir_empresa" not in inspect.getsource(fn):
                faltando.append(f"{sorted(rota.methods)} {rota.path}")
        self.assertEqual(faltando, [], "rotas sem verificação de dono da empresa")


if __name__ == "__main__":
    unittest.main()
