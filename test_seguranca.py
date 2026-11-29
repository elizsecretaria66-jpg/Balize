import os
import unittest
from unittest import mock

# fastapi pode não estar instalado onde os testes rodam; só importamos o que é puro.
try:
    from app import seguranca as S
except ModuleNotFoundError:  # pragma: no cover
    S = None


@unittest.skipIf(S is None, "fastapi não instalado")
class TestSeguranca(unittest.TestCase):
    def test_sem_senha_o_acesso_fica_aberto(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(S.acesso_protegido())
            S.exigir_acesso(None)  # não levanta erro

    def test_com_senha_exige_token_valido(self):
        with mock.patch.dict(os.environ, {"SENHA_DE_ACESSO": "abc123"}, clear=True):
            self.assertTrue(S.acesso_protegido())
            self.assertTrue(S.senha_correta("abc123"))
            self.assertFalse(S.senha_correta("errada"))
            token = S.criar_token()
            self.assertTrue(S.token_valido(token))
            S.exigir_acesso(f"Bearer {token}")
            with self.assertRaises(Exception):
                S.exigir_acesso(None)
            with self.assertRaises(Exception):
                S.exigir_acesso("Bearer lixo")

    def test_token_expirado_ou_adulterado_e_rejeitado(self):
        with mock.patch.dict(os.environ, {"SENHA_DE_ACESSO": "abc123"}, clear=True):
            self.assertFalse(S.token_valido(S.criar_token(validade_segundos=-5)))
            corpo, assinatura = S.criar_token().split(".")
            self.assertFalse(S.token_valido(f"{corpo}.{assinatura[:-2]}xx"))

    def test_trocar_a_senha_invalida_os_tokens(self):
        with mock.patch.dict(os.environ, {"SENHA_DE_ACESSO": "abc123"}, clear=True):
            token = S.criar_token()
        with mock.patch.dict(os.environ, {"SENHA_DE_ACESSO": "outra"}, clear=True):
            self.assertFalse(S.token_valido(token))

    def test_hash_de_senha_nao_guarda_texto_puro(self):
        h = S.gerar_hash_senha("minha-senha-forte")
        self.assertNotIn("minha-senha-forte", h)
        self.assertTrue(S.verificar_senha("minha-senha-forte", h))
        self.assertFalse(S.verificar_senha("outra", h))
        self.assertNotEqual(h, S.gerar_hash_senha("minha-senha-forte"))  # sal diferente

    def test_token_carrega_papel_e_admin_so_com_papel_admin(self):
        env = {"ADMIN_EMAIL": "dono@balize.com", "ADMIN_SENHA": "senha-do-dono"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertTrue(S.acesso_protegido())
            self.assertTrue(S.credenciais_admin_corretas(" DONO@balize.com ", "senha-do-dono"))
            self.assertFalse(S.credenciais_admin_corretas("dono@balize.com", "errada"))
            t_admin = S.criar_token(papel="admin", sub="admin")
            t_cliente = S.criar_token(papel="cliente", sub="abc")
            self.assertEqual(S.dados_do_token(t_cliente), {"papel": "cliente", "sub": "abc"})
            S.exigir_admin(f"Bearer {t_admin}")
            with self.assertRaises(Exception):
                S.exigir_admin(f"Bearer {t_cliente}")
            with self.assertRaises(Exception):
                S.exigir_admin(None)

    def test_admin_nunca_fica_aberto_sem_configuracao(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(Exception):
                S.exigir_admin(None)


if __name__ == "__main__":
    unittest.main()
