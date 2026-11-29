import type { TransacaoBancaria } from "@/lib/types";
import { StatusBadge } from "./status-badge";

interface TransacaoItemProps {
  transacao: TransacaoBancaria;
  onAprovarConciliacao?: (id: string) => void;
  onDesfazer?: (id: string) => void;
  onVincular?: (id: string) => void;
  onCategorizarManualmente?: (id: string) => void;
  onExcluir?: (id: string) => void;
}

const brl = (v: number) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

function formatarValor(valor: number, tipo: "ENTRADA" | "SAIDA") {
  return `${tipo === "SAIDA" ? "-" : "+"} ${brl(valor)}`;
}

function formatarData(iso: string) {
  return new Date(iso + "T00:00:00").toLocaleDateString("pt-BR");
}

const BTN = "rounded px-3 py-1.5 text-xs font-medium transition-colors";
const BTN_CONTORNO = `${BTN} border hover:bg-white/5`;

export function TransacaoItem({
  transacao,
  onAprovarConciliacao,
  onDesfazer,
  onVincular,
  onCategorizarManualmente,
  onExcluir,
}: TransacaoItemProps) {
  const status = transacao.status_conciliacao;
  const ehSugestao = status === "SUGESTAO";
  const temComprovante = !!transacao.documento_id_fk;
  const contorno = { borderColor: "var(--cor-linha)", color: "var(--cor-texto)" };

  return (
    <div
      className="flex items-start justify-between gap-4 border-b px-4 py-4"
      style={{
        borderColor: "var(--cor-linha)",
        borderLeft: ehSugestao ? "3px solid var(--cor-conciliado)" : "3px solid transparent",
        background: ehSugestao ? "var(--cor-conciliado-suave)" : "transparent",
      }}
    >
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="font-dado text-xs" style={{ color: "var(--cor-texto-suave)" }}>
            {formatarData(transacao.data)}
          </span>
          <StatusBadge status={status} />
        </div>
        <p className="mt-1 truncate text-sm" style={{ color: "var(--cor-texto)" }}>
          {transacao.descricao_extrato}
        </p>

        {temComprovante && (
          <p className="mt-1 truncate text-xs" style={{ color: "var(--cor-conciliado)" }}>
            Comprovante: {transacao.documento_descricao ?? "vinculado"}
            {transacao.documento_valor != null && ` · ${brl(transacao.documento_valor)}`}
            {transacao.documento_data && ` · ${formatarData(transacao.documento_data)}`}
          </p>
        )}
        {transacao.categoria_nome && (
          <p className="mt-0.5 truncate text-xs" style={{ color: "var(--cor-texto-suave)" }}>
            Categoria: {transacao.categoria_nome}
          </p>
        )}
        {ehSugestao && (
          <p className="mt-2 text-xs" style={{ color: "var(--cor-conciliado)" }}>
            Valor e data batem com um comprovante lido. Confirme para conciliar.
          </p>
        )}

        <div className="mt-3 flex flex-wrap gap-2">
          {ehSugestao && onAprovarConciliacao && (
            <button
              onClick={() => onAprovarConciliacao(transacao.id)}
              className={`${BTN} text-[#13151f] hover:opacity-90`}
              style={{ background: "var(--cor-conciliado)" }}
            >
              Aprovar conciliação
            </button>
          )}
          {ehSugestao && onDesfazer && (
            <button onClick={() => onDesfazer(transacao.id)} className={BTN_CONTORNO} style={contorno}>
              Rejeitar
            </button>
          )}
          {status === "CONCILIADO" && onDesfazer && (
            <button onClick={() => onDesfazer(transacao.id)} className={BTN_CONTORNO} style={contorno}>
              Desfazer
            </button>
          )}
          {status === "PENDENTE" && onVincular && (
            <button onClick={() => onVincular(transacao.id)} className={BTN_CONTORNO} style={contorno}>
              Vincular comprovante
            </button>
          )}
          {onCategorizarManualmente && (
            <button onClick={() => onCategorizarManualmente(transacao.id)} className={BTN_CONTORNO} style={contorno}>
              {transacao.categoria_id ? "Alterar categoria" : "Categorizar"}
            </button>
          )}
          {onExcluir && (
            <button onClick={() => onExcluir(transacao.id)} className={`${BTN} text-rose-400 hover:bg-rose-500/10`}>
              Excluir
            </button>
          )}
        </div>
      </div>

      <span
        className="font-dado shrink-0 text-sm font-semibold"
        style={{ color: transacao.tipo === "SAIDA" ? "var(--cor-erro)" : "var(--cor-conciliado)" }}
      >
        {formatarValor(transacao.valor, transacao.tipo)}
      </span>
    </div>
  );
}
