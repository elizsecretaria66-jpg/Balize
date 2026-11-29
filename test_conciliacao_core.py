import unittest
from datetime import date
from types import SimpleNamespace as NS

from app.services.conciliacao_core import casar, casar_sem_data, escolher_regra, similaridade


def tx(dia, valor, desc=""):
    return NS(data=date(2026, 9, dia), valor=valor, descricao_extrato=desc)


def doc(dia, valor, desc=""):
    return NS(data_emissao=date(2026, 9, dia) if dia else None, valor_total=valor, descricao=desc)


class TestCasar(unittest.TestCase):
    def test_match_perfeito_e_sugestao(self):
        pares = casar([tx(10, 50.0), tx(10, 80.0)], [doc(11, 50.0), doc(16, 80.0)])
        difs = sorted(p[2] for p in pares)
        self.assertEqual(difs, [1, 6])

    def test_fora_da_janela_ou_valor_diferente_nao_casa(self):
        self.assertEqual(casar([tx(1, 50.0)], [doc(20, 50.0)]), [])
        self.assertEqual(casar([tx(1, 50.0)], [doc(1, 50.5)]), [])

    def test_empate_de_valor_usa_a_descricao(self):
        t1, t2 = tx(10, 30.0, "Assinatura Netflix"), tx(10, 30.0, "Farmácia Popular")
        d1, d2 = doc(10, 30.0, "Compra farmácia"), doc(10, 30.0, "Assinatura Netflix mensal")
        pares = {id(p[0]): p[1] for p in casar([t1, t2], [d1, d2])}
        self.assertIs(pares[id(t1)], d2)
        self.assertIs(pares[id(t2)], d1)

    def test_cada_comprovante_so_e_usado_uma_vez(self):
        pares = casar([tx(10, 30.0), tx(10, 30.0)], [doc(10, 30.0)])
        self.assertEqual(len(pares), 1)

    def test_sem_data_so_quando_valor_unico(self):
        ok = casar_sem_data([tx(5, 99.9)], [doc(None, 99.9)])
        self.assertEqual(len(ok), 1)
        ambiguo = casar_sem_data([tx(5, 99.9), tx(6, 99.9)], [doc(None, 99.9)])
        self.assertEqual(ambiguo, [])


class TestRegras(unittest.TestCase):
    def test_regra_mais_longa_vence_e_olha_o_comprovante(self):
        regras = [NS(palavra_chave="UBER"), NS(palavra_chave="UBER EATS")]
        self.assertEqual(escolher_regra(["PAG*UBER EATS SP"], regras).palavra_chave, "UBER EATS")
        self.assertEqual(escolher_regra(["PIX 123", "Corrida Uber"], regras).palavra_chave, "UBER")
        self.assertIsNone(escolher_regra(["Mercado"], regras))

    def test_similaridade(self):
        self.assertGreater(similaridade("Compra em mercado", "COMPRA EM MERCADO"), 0.95)
        self.assertEqual(similaridade("", "x"), 0.0)


if __name__ == "__main__":
    unittest.main()
