import unittest
from datetime import date

from app.services import parsers as P

EXTRATO_TEXTO = """EXTRATO BANCÁRIO — EXEMPLO
Período: 01/09/2026 a 30/09/2026 Moeda: Real (R$)
Data Descrição / histórico Entrada (R$) Saída (R$) Saldo (R$)
02/09/2026 Compra em mercado — 186,40 2.313,60
03/09/2026 Transferência recebida — exemplo 850,00 — 3.163,60
05/09/2026 Conta de energia — 142,75 3.020,85
08/09/2026 Salário — exemplo 2.400,00 — 5.320,95
22/09/2026 Transferência recebida — exemplo — — 4.412,10
28/09/2026 Compra em loja — 120,10 4.262,10
Todos os nomes são inventados."""

RECIBO = """Mercado DÉBITO
Data: 02/09/2026
Estabelecimento: Supermercado Exemplo Ltda
CNPJ: 12.345.678/0001-90
Descrição: Compra em mercado
Valor: R$ 186,40
AUTH: COMPROVANTE-0020926-MERC"""


class TestValoresEDatas(unittest.TestCase):
    def test_dinheiro(self):
        self.assertEqual(P.parse_dinheiro("R$ 1.234,56"), 1234.56)
        self.assertEqual(P.parse_dinheiro("186,40"), 186.40)
        self.assertEqual(P.parse_dinheiro("(12,00)"), -12.0)
        self.assertEqual(P.parse_dinheiro("12,00-"), -12.0)
        self.assertIsNone(P.parse_dinheiro("—"))
        self.assertIsNone(P.parse_dinheiro("abc"))

    def test_datas(self):
        self.assertEqual(P.parse_data("02/09/2026"), date(2026, 9, 2))
        self.assertEqual(P.parse_data("02/09/26"), date(2026, 9, 2))
        self.assertEqual(P.parse_data("2026-09-02"), date(2026, 9, 2))
        self.assertEqual(P.parse_data("2 set 2026"), date(2026, 9, 2))
        self.assertEqual(P.parse_data("2 de setembro de 2026"), date(2026, 9, 2))
        self.assertIsNone(P.parse_data("31/02/2026"))


class TestExtrato(unittest.TestCase):
    def test_texto_le_colunas_e_sinais(self):
        mov = P.parse_extrato_texto(EXTRATO_TEXTO)
        self.assertEqual(len(mov), 5)  # a linha "— —" (sem valor) é ignorada
        por_desc = {m["descricao"]: m["valor"] for m in mov}
        self.assertEqual(por_desc["Compra em mercado"], -186.40)
        self.assertEqual(por_desc["Transferência recebida — exemplo"], 850.00)
        self.assertEqual(por_desc["Compra em loja"], -120.10)  # o saldo NÃO vai para a descrição

    def test_tabela_com_colunas_entrada_saida(self):
        tabela = [
            ["Data", "Descrição / histórico", "Entrada (R$)", "Saída (R$)", "Saldo (R$)"],
            ["02/09/2026", "Compra em mercado", "—", "186,40", "2.313,60"],
            ["03/09/2026", "Transferência recebida — exemplo", "850,00", "—", "3.163,60"],
            ["22/09/2026", "Transferência recebida — exemplo", "—", "—", "4.412,10"],
        ]
        mov = P.parse_extrato_tabela(tabela)
        self.assertEqual([m["valor"] for m in mov], [-186.40, 850.00])

    def test_coluna_unica_de_valor_usa_o_saldo_para_achar_o_sinal(self):
        tabela = [
            ["Data", "Histórico", "Valor", "Saldo"],
            ["01/09/2026", "Depósito", "1.000,00", "3.500,00"],
            ["02/09/2026", "Pagamento", "200,00", "3.300,00"],
        ]
        mov = P.parse_extrato_tabela(tabela[:1] + [["00/00/0000", "x", "x", "2.500,00"]] + tabela[1:])
        # primeira linha válida sem saldo anterior fica com o sinal impresso; a seguinte usa a variação
        self.assertEqual(mov[-1]["valor"], -200.00)

    def test_fitid_estavel_e_ocorrencias_diferentes(self):
        a = P.gerar_fitid("E1", date(2026, 9, 2), "Compra", -10.0, 1)
        self.assertEqual(a, P.gerar_fitid("E1", date(2026, 9, 2), "Compra", -10.0, 1))
        self.assertNotEqual(a, P.gerar_fitid("E1", date(2026, 9, 2), "Compra", -10.0, 2))


class TestComprovantes(unittest.TestCase):
    def test_campos(self):
        self.assertEqual(P.extrair_valor(RECIBO), 186.40)
        self.assertEqual(P.extrair_data(RECIBO), date(2026, 9, 2))
        self.assertEqual(P.extrair_cnpj_cpf(RECIBO), "12.345.678/0001-90")
        self.assertEqual(P.extrair_descricao(RECIBO), "Compra em mercado")
        self.assertEqual(P.inferir_tipo(RECIBO), "RECIBO")
        self.assertEqual(P.inferir_tipo("Boleto bancário\nLinha digitável 123"), "BOLETO")

    def test_total_tem_prioridade_sobre_valor(self):
        self.assertEqual(P.extrair_valor("Valor unitário: R$ 10,00\nTOTAL R$ 30,00"), 30.00)

    def test_divide_varios_comprovantes(self):
        dois = RECIBO + "\nPagamento PAGAMENTO\nData: 05/09/2026\nValor: R$ 142,75\nAUTH: X"
        blocos = P.dividir_em_comprovantes(dois)
        self.assertEqual(len(blocos), 2)
        self.assertEqual(P.extrair_valor(blocos[1]), 142.75)


if __name__ == "__main__":
    unittest.main()
