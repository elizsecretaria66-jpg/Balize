"""Teste de regressão com PDFs de exemplo: roda só onde pdfplumber/opencv/tesseract existem."""
import os
import unittest

try:
    from app.services import parsers as P
    from app.services.leitura import blocos_de_comprovantes, movimentos_do_pdf
    DISPONIVEL = True
except Exception:  # bibliotecas de leitura ausentes
    DISPONIVEL = False

PASTA = os.path.join(os.path.dirname(__file__), "fixtures")


def _ler(nome):
    with open(os.path.join(PASTA, nome), "rb") as f:
        return f.read()


@unittest.skipUnless(DISPONIVEL, "bibliotecas de leitura de PDF não instaladas")
class TestPdfsReais(unittest.TestCase):
    def test_extrato_simulado(self):
        mov = movimentos_do_pdf(_ler("extrato_simulado.pdf"))
        self.assertEqual(len(mov), 13)
        entradas = round(sum(m["valor"] for m in mov if m["valor"] > 0), 2)
        saidas = round(-sum(m["valor"] for m in mov if m["valor"] < 0), 2)
        self.assertEqual((entradas, saidas), (3250.00, 1487.90))  # bate com o resumo do PDF

    def test_comprovantes_ficticios(self):
        blocos = blocos_de_comprovantes(_ler("comprovantes_ficticios.pdf"), ".pdf")
        self.assertEqual(len(blocos), 13)
        for b in blocos:
            self.assertIsNotNone(P.extrair_valor(b))
            self.assertIsNotNone(P.extrair_data(b))
            self.assertIsNotNone(P.extrair_cnpj_cpf(b))


if __name__ == "__main__":
    unittest.main()
