"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { UploadZone } from "@/components/conciliacao/upload-zone";
import { TransacaoItem } from "@/components/conciliacao/transacao-item";
import { ComprovanteItem } from "@/components/conciliacao/comprovante-item";
import {
  aprovarConciliacao, categorizarTransacao, desfazerConciliacao, excluirDocumento, excluirTransacao,
  limparDocumentos, limparTransacoes, listarCategorias, listarDocumentos, listarTransacoes,
  processarConciliacao, uploadComprovante, uploadExtrato, vincularComprovante,
} from "@/lib/api";
import { brl, dataBR } from "@/lib/format";
import { useEmpresa } from "@/lib/empresa-context";
import type { Categoria, ComprovanteExtraido, Documento, StatusConciliacao, TransacaoBancaria } from "@/lib/types";

type Filtro = "TODAS" | StatusConciliacao;

const ROTULO_STATUS: Record<StatusConciliacao, string> = {
  PENDENTE: "Pendente",
  SUGESTAO: "Sugestão",
  CONCILIADO: "Conciliado",
};

function nomeArquivo(d: Documento) {
  const arquivo = d.url_arquivo_local.split(/[\\/]/).pop() ?? "documento";
  return arquivo.includes("__") ? arquivo.split("__").slice(1).join("__") : arquivo;
}

function documentoParaCard(d: Documento): ComprovanteExtraido {
  const lidos = [d.valor_total, d.data_emissao, d.cnpj_emissor].filter((x) => x != null).length;
  return {
    documento_id: d.id,
    valor_total: d.valor_total,
    data_emissao: d.data_emissao,
    cnpj_cpf: d.cnpj_emissor,
    confianca_extracao: lidos === 3 ? "ALTA" : lidos > 0 ? "PARCIAL" : "BAIXA",
    nome_arquivo: nomeArquivo(d),
    descricao: d.descricao,
  };
}

export default function PaginaConciliacao() {
  const { empresa } = useEmpresa();
  const [transacoes, setTransacoes] = useState<TransacaoBancaria[]>([]);
  const [documentos, setDocumentos] = useState<Documento[]>([]);
  const [categorias, setCategorias] = useState<Categoria[]>([]);
  const [carregandoExtrato, setCarregandoExtrato] = useState(false);
  const [carregandoComprovante, setCarregandoComprovante] = useState(false);
  const [processando, setProcessando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<Filtro>("TODAS");
  const [busca, setBusca] = useState("");
  const [categorizandoId, setCategorizandoId] = useState<string | null>(null);
  const [categoriaEscolhida, setCategoriaEscolhida] = useState("");
  const [vinculandoId, setVinculandoId] = useState<string | null>(null);
  const [documentoEscolhido, setDocumentoEscolhido] = useState("");

  const carregar = useCallback(async () => {
    try {
      const [t, d, c] = await Promise.all([
        listarTransacoes(empresa.id),
        listarDocumentos(empresa.id),
        listarCategorias(empresa.id),
      ]);
      setTransacoes(t);
      setDocumentos(d);
      setCategorias(c);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Erro ao carregar dados.");
    }
  }, [empresa.id]);

  useEffect(() => {
    carregar();
  }, [carregar]);

  const contagem = useMemo(
    () => ({
      TODAS: transacoes.length,
      PENDENTE: transacoes.filter((t) => t.status_conciliacao === "PENDENTE").length,
      SUGESTAO: transacoes.filter((t) => t.status_conciliacao === "SUGESTAO").length,
      CONCILIADO: transacoes.filter((t) => t.status_conciliacao === "CONCILIADO").length,
    }),
    [transacoes]
  );

  const visiveis = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return transacoes.filter(
      (t) =>
        (filtro === "TODAS" || t.status_conciliacao === filtro) &&
        (!termo || t.descricao_extrato.toLowerCase().includes(termo))
    );
  }, [transacoes, filtro, busca]);

  // Comprovantes lidos que ainda não estão ligados a nenhuma transação
  const documentosLivres = useMemo(() => {
    const usados = new Set(transacoes.map((t) => t.documento_id_fk).filter(Boolean));
    return documentos.filter((d) => d.status_processamento === "PROCESSADO" && d.valor_total != null && !usados.has(d.id));
  }, [transacoes, documentos]);

  const transacaoDoVinculo = transacoes.find((t) => t.id === vinculandoId) ?? null;
  const opcoesVinculo = useMemo(() => {
    if (!transacaoDoVinculo) return [];
    const mesmoValor = (d: Documento) => Math.abs((d.valor_total ?? 0) - transacaoDoVinculo.valor) < 0.011;
    return [...documentosLivres].sort((a, b) => Number(mesmoValor(b)) - Number(mesmoValor(a)));
  }, [documentosLivres, transacaoDoVinculo]);

  async function executar(fn: () => Promise<unknown>, msgErro: string) {
    setErro(null);
    try {
      await fn();
      await carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : msgErro);
    }
  }

  async function enviarExtratos(arquivos: File[]) {
    setErro(null);
    setAviso(null);
    setCarregandoExtrato(true);
    try {
      let novos = 0, dup = 0;
      const problemas: string[] = [];
      for (const a of arquivos) {
        const r = await uploadExtrato(a, empresa.id);
        novos += r.processados;
        dup += r.duplicados_ignorados;
        problemas.push(...r.erros);
      }
      setAviso(`${novos} transação(ões) importada(s), ${dup} duplicada(s) ignorada(s).`);
      if (problemas.length) setErro(problemas.join(" "));
      await carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível importar o extrato.");
    } finally {
      setCarregandoExtrato(false);
    }
  }

  async function enviarComprovantes(arquivos: File[]) {
    setErro(null);
    setAviso(null);
    setCarregandoComprovante(true);
    try {
      let lidos = 0, dup = 0;
      const problemas: string[] = [];
      for (const a of arquivos) {
        const r = await uploadComprovante(a, empresa.id);
        lidos += r.lidos;
        dup += r.duplicados_ignorados;
        problemas.push(...r.erros);
      }
      setAviso(`${lidos} comprovante(s) lido(s), ${dup} duplicado(s) ignorado(s).`);
      if (problemas.length) setErro(problemas.join(" "));
      await carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível ler o comprovante.");
    } finally {
      setCarregandoComprovante(false);
    }
  }

  async function rodarConciliacao() {
    setErro(null);
    setProcessando(true);
    try {
      const r = await processarConciliacao(empresa.id);
      setAviso(
        `${r.conciliados} conciliada(s), ${r.sugestoes} sugestão(ões) para revisar, ${r.categorizados_automaticamente} categorizada(s) por regra, ${r.sem_match} ainda sem comprovante.`
      );
      await carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao processar a conciliação.");
    } finally {
      setProcessando(false);
    }
  }

  function excluirT(id: string) {
    if (!window.confirm("Excluir esta transação? Essa ação não pode ser desfeita.")) return;
    executar(() => excluirTransacao(id), "Falha ao excluir.");
  }

  function excluirD(id: string) {
    if (!window.confirm("Excluir este comprovante? Transações vinculadas voltam a ficar pendentes.")) return;
    executar(() => excluirDocumento(id), "Falha ao excluir.");
  }

  function limparTudo(qual: "transacoes" | "documentos") {
    const texto =
      qual === "transacoes"
        ? "Apagar TODAS as transações importadas? Essa ação não pode ser desfeita."
        : "Apagar TODOS os comprovantes? Transações vinculadas voltam a ficar pendentes.";
    if (!window.confirm(texto)) return;
    setAviso(null);
    executar(() => (qual === "transacoes" ? limparTransacoes(empresa.id) : limparDocumentos(empresa.id)), "Falha ao limpar.");
  }

  async function confirmarCategoria() {
    if (!categorizandoId || !categoriaEscolhida) return;
    const id = categorizandoId;
    setCategorizandoId(null);
    setCategoriaEscolhida("");
    await executar(() => categorizarTransacao(id, categoriaEscolhida), "Falha ao categorizar.");
  }

  async function confirmarVinculo() {
    if (!vinculandoId || !documentoEscolhido) return;
    const id = vinculandoId;
    setVinculandoId(null);
    setDocumentoEscolhido("");
    await executar(() => vincularComprovante(id, documentoEscolhido), "Falha ao vincular.");
  }

  function exportarCSV() {
    const cab = ["Data", "Descrição", "Tipo", "Valor", "Status", "Categoria", "Comprovante"];
    const linhas = visiveis.map((t) => [
      dataBR(t.data),
      t.descricao_extrato,
      t.tipo === "ENTRADA" ? "Entrada" : "Saída",
      (t.tipo === "SAIDA" ? -t.valor : t.valor).toFixed(2).replace(".", ","),
      ROTULO_STATUS[t.status_conciliacao],
      t.categoria_nome ?? "",
      t.documento_descricao ?? "",
    ]);
    const csv = [cab, ...linhas].map((l) => l.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(";")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }));
    a.download = `transacoes-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
  }

  const abas: { id: Filtro; rotulo: string }[] = [
    { id: "TODAS", rotulo: "Todas" },
    { id: "PENDENTE", rotulo: "Pendentes" },
    { id: "SUGESTAO", rotulo: "Sugestões" },
    { id: "CONCILIADO", rotulo: "Conciliadas" },
  ];

  return (
    <main className="mx-auto min-h-screen max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      <header className="mb-8 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold" style={{ color: "var(--cor-texto)" }}>Conciliação Bancária</h1>
          <p className="mt-1 text-sm" style={{ color: "var(--cor-texto-suave)" }}>
            {contagem.PENDENTE} pendentes · {contagem.SUGESTAO} sugestões aguardando aprovação · {contagem.CONCILIADO} conciliadas
          </p>
        </div>
        <button
          onClick={rodarConciliacao}
          disabled={processando}
          className="rounded-lg btn-grad px-4 py-2 text-sm font-medium  transition-colors disabled:opacity-60"
        >
          {processando ? "Processando…" : "Rodar conciliação automática"}
        </button>
      </header>

      {erro && <div className="mb-4 rounded-lg bg-rose-500/10 px-4 py-3 text-sm text-rose-400">{erro}</div>}
      {aviso && <div className="mb-4 rounded-lg bg-emerald-500/10 px-4 py-3 text-sm text-emerald-400">{aviso}</div>}

      <section className="mb-10 grid grid-cols-1 gap-4 md:grid-cols-2">
        <UploadZone titulo="Extrato bancário" descricao="Arraste aqui seu extrato (.OFX ou .PDF)" formatosAceitos=".ofx,.pdf" formatosLegiveis="OFX ou PDF" carregando={carregandoExtrato} onArquivos={enviarExtratos} />
        <UploadZone titulo="Comprovantes e notas" descricao="Arraste aqui recibos, notas ou boletos (.PDF, .PNG, .JPG)" formatosAceitos=".pdf,.png,.jpg,.jpeg" formatosLegiveis="PDF, PNG ou JPG" carregando={carregandoComprovante} onArquivos={enviarComprovantes} />
      </section>

      <section className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <div className="min-w-0">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold" style={{ color: "var(--cor-texto-suave)" }}>Transações do extrato</h2>
            <div className="flex items-center gap-3">
              {visiveis.length > 0 && (
                <button onClick={exportarCSV} className="text-xs font-medium text-emerald-400 hover:underline">Exportar CSV</button>
              )}
              {transacoes.length > 0 && (
                <button onClick={() => limparTudo("transacoes")} className="text-xs text-slate-500 hover:text-rose-400">Limpar todas</button>
              )}
            </div>
          </div>

          <div className="mb-2 flex flex-wrap gap-1.5">
            {abas.map((a) => (
              <button
                key={a.id}
                onClick={() => setFiltro(a.id)}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium ${filtro === a.id ? "bg-amber-500/10 text-amber-400" : "text-slate-400 hover:bg-white/5"}`}
              >
                {a.rotulo} ({contagem[a.id]})
              </button>
            ))}
          </div>
          <input
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
            placeholder="Buscar na descrição…"
            className="mb-2 w-full rounded-lg border border-line bg-card px-3 py-1.5 text-sm"
          />

          <div className="border" style={{ borderColor: "var(--cor-linha)", background: "var(--cor-superficie)" }}>
            {transacoes.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm" style={{ color: "var(--cor-texto-suave)" }}>
                Nenhuma transação importada ainda. Envie um extrato acima para começar.
              </p>
            ) : visiveis.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm" style={{ color: "var(--cor-texto-suave)" }}>
                Nenhuma transação neste filtro.
              </p>
            ) : (
              visiveis.map((t) => (
                <TransacaoItem
                  key={t.id}
                  transacao={t}
                  onAprovarConciliacao={(id) => executar(() => aprovarConciliacao(id), "Falha ao aprovar.")}
                  onDesfazer={(id) => executar(() => desfazerConciliacao(id), "Falha ao desfazer.")}
                  onVincular={(id) => setVinculandoId(id)}
                  onCategorizarManualmente={(id) => setCategorizandoId(id)}
                  onExcluir={excluirT}
                />
              ))
            )}
          </div>
        </div>

        <div className="min-w-0">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold" style={{ color: "var(--cor-texto-suave)" }}>
              Comprovantes lidos ({documentosLivres.length} sem vínculo)
            </h2>
            {documentos.length > 0 && (
              <button onClick={() => limparTudo("documentos")} className="text-xs text-slate-500 hover:text-rose-400">Limpar todos</button>
            )}
          </div>
          <div className="border" style={{ borderColor: "var(--cor-linha)", background: "var(--cor-superficie)" }}>
            {documentos.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm" style={{ color: "var(--cor-texto-suave)" }}>Nenhum comprovante enviado ainda.</p>
            ) : (
              documentos.map((d) => <ComprovanteItem key={d.id} comprovante={documentoParaCard(d)} onExcluir={excluirD} />)
            )}
          </div>
        </div>
      </section>

      {categorizandoId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 px-4">
          <div className="w-full max-w-sm rounded-xl bg-card p-6 shadow-lg">
            <h3 className="text-base font-semibold text-slate-100">Categorizar transação</h3>
            <select value={categoriaEscolhida} onChange={(e) => setCategoriaEscolhida(e.target.value)} className="mt-4 w-full rounded-lg border border-line px-3 py-2 text-sm">
              <option value="">Escolha uma categoria…</option>
              {categorias.map((c) => <option key={c.id} value={c.id}>{c.codigo} · {c.nome_categoria}</option>)}
            </select>
            <div className="mt-5 flex justify-end gap-2">
              <button onClick={() => { setCategorizandoId(null); setCategoriaEscolhida(""); }} className="rounded-lg px-4 py-2 text-sm text-slate-300 hover:bg-white/5">Cancelar</button>
              <button onClick={confirmarCategoria} disabled={!categoriaEscolhida} className="rounded-lg btn-grad px-4 py-2 text-sm font-medium disabled:opacity-50">Salvar</button>
            </div>
          </div>
        </div>
      )}

      {transacaoDoVinculo && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 px-4">
          <div className="w-full max-w-md rounded-xl bg-card p-6 shadow-lg">
            <h3 className="text-base font-semibold text-slate-100">Vincular comprovante</h3>
            <p className="mt-1 text-sm text-slate-400">
              {transacaoDoVinculo.descricao_extrato} · {brl(transacaoDoVinculo.valor)} · {dataBR(transacaoDoVinculo.data)}
            </p>
            {opcoesVinculo.length === 0 ? (
              <p className="mt-4 rounded-lg bg-white/5 px-3 py-3 text-sm text-slate-300">
                Não há comprovantes livres. Envie o comprovante na caixa &quot;Comprovantes e notas&quot;.
              </p>
            ) : (
              <select value={documentoEscolhido} onChange={(e) => setDocumentoEscolhido(e.target.value)} className="mt-4 w-full rounded-lg border border-line px-3 py-2 text-sm">
                <option value="">Escolha o comprovante…</option>
                {opcoesVinculo.map((d) => (
                  <option key={d.id} value={d.id}>
                    {(d.descricao ?? nomeArquivo(d))} — {brl(d.valor_total ?? 0)} — {dataBR(d.data_emissao)}
                    {Math.abs((d.valor_total ?? 0) - transacaoDoVinculo.valor) < 0.011 ? " ★ mesmo valor" : ""}
                  </option>
                ))}
              </select>
            )}
            <div className="mt-5 flex justify-end gap-2">
              <button onClick={() => { setVinculandoId(null); setDocumentoEscolhido(""); }} className="rounded-lg px-4 py-2 text-sm text-slate-300 hover:bg-white/5">Cancelar</button>
              <button onClick={confirmarVinculo} disabled={!documentoEscolhido} className="rounded-lg btn-grad px-4 py-2 text-sm font-medium disabled:opacity-50">Vincular e conciliar</button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
