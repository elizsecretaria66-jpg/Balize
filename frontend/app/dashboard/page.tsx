"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertCircle, AlertTriangle, ArrowDownLeft, ArrowUpRight, Inbox, Wallet } from "lucide-react";
import { obterDFC, obterDashboard } from "@/lib/api";
import { brl, mesBR } from "@/lib/format";
import { useEmpresa } from "@/lib/empresa-context";
import type { DashboardDados, MesDFC } from "@/lib/types";

export default function PaginaDashboard() {
  const { empresa } = useEmpresa();
  const [d, setD] = useState<DashboardDados | null>(null);
  const [meses, setMeses] = useState<MesDFC[]>([]);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    obterDashboard(empresa.id).then(setD).catch((e) => setErro(e.message));
    obterDFC(empresa.id).then((r) => setMeses(r.meses.slice(-6))).catch(() => {});
  }, [empresa.id]);

  const maxFluxo = Math.max(1, ...meses.flatMap((m) => [m.entradas, m.saidas]));

  const kpis = [
    { label: "Saldo em contas", valor: d ? brl(d.saldo) : "—", nota: "Entradas − saídas dos extratos importados", icon: Wallet, bg: "bg-blue-500/10", cor: "text-blue-400" },
    { label: "A receber (30 dias)", valor: d ? brl(d.a_receber_30d) : "—", nota: "Lançamentos pendentes", icon: ArrowUpRight, bg: "bg-emerald-500/10", cor: "text-emerald-500" },
    { label: "A pagar (30 dias)", valor: d ? brl(d.a_pagar_30d) : "—", nota: "Lançamentos pendentes", icon: ArrowDownLeft, bg: "bg-rose-500/10", cor: "text-rose-400" },
    { label: "Pendências de conciliação", valor: d ? String(d.pendencias_conciliacao) : "—", nota: "Transações aguardando ação", icon: AlertCircle, bg: "bg-amber-500/10", cor: "text-amber-500", destaque: true },
  ];

  const alertas: { texto: string; href: string }[] = [];
  if (d?.lancamentos_vencidos) alertas.push({ texto: `${d.lancamentos_vencidos} conta(s) vencida(s) sem baixa`, href: "/contas-a-pagar-receber" });
  if (d?.pendencias_conciliacao) alertas.push({ texto: `${d.pendencias_conciliacao} transação(ões) pendente(s) de conciliação`, href: "/conciliacao" });
  if (d?.documentos_com_erro) alertas.push({ texto: `${d.documentos_com_erro} documento(s) com erro de leitura`, href: "/documentos" });

  return (
    <main className="mx-auto max-w-6xl px-6 py-10">
      <header className="mb-8">
        <h1 className="text-2xl font-bold text-slate-100">Visão Geral</h1>
        <p className="mt-1 text-sm text-slate-400">{empresa.nome}</p>
      </header>

      {erro && <p className="mb-4 rounded-lg bg-rose-500/10 px-4 py-3 text-sm text-rose-400">{erro}</p>}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="flex flex-col gap-4 lg:col-span-2">
      {meses.length > 0 && (
        <section className="rounded-2xl border border-line bg-card p-5 shadow-sm">
          <h2 className="mb-4 text-sm font-semibold text-slate-200">Entradas e saídas por mês</h2>
          <div className="flex flex-col gap-4">
            {meses.map((m) => (
              <div key={m.mes}>
                <div className="mb-1 flex items-center justify-between text-xs text-slate-400">
                  <span className="capitalize">{mesBR(m.mes)}</span>
                  <span className={`font-mono ${m.saldo >= 0 ? "text-emerald-400" : "text-rose-400"}`}>{brl(m.saldo)}</span>
                </div>
                <div className="mb-1 flex items-center gap-2">
                  <div className="h-2 rounded bg-emerald-500" style={{ width: `${Math.max(2, (m.entradas / maxFluxo) * 70)}%` }} />
                  <span className="font-mono text-xs text-slate-400">{brl(m.entradas)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <div className="h-2 rounded bg-rose-500" style={{ width: `${Math.max(2, (m.saidas / maxFluxo) * 70)}%` }} />
                  <span className="font-mono text-xs text-slate-400">{brl(m.saidas)}</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section>
        <h2 className="mb-3 text-sm font-semibold text-slate-200">Alertas</h2>
        {alertas.length > 0 ? (
          <div className="divide-y divide-line rounded-2xl border border-line bg-card shadow-sm">
            {alertas.map((a) => (
              <Link key={a.texto} href={a.href} className="flex items-center gap-3 px-5 py-4 text-sm text-slate-200 transition-colors hover:bg-white/5">
                <AlertTriangle size={18} className="text-amber-500" />
                {a.texto}
              </Link>
            ))}
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-line bg-white/[0.03] px-6 py-12 text-center">
            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-sky-500/10">
              <Inbox size={26} className="text-sky-500" strokeWidth={1.75} />
            </div>
            <p className="text-sm font-medium text-slate-200">Tudo tranquilo por aqui</p>
            <p className="mt-1 max-w-sm text-sm text-slate-400">
              Alertas de vencimento, documentos com erro e transações pendentes aparecem aqui.
            </p>
            <Link href="/conciliacao" className="mt-5 inline-flex items-center gap-2 rounded-lg btn-grad px-4 py-2 text-sm font-medium  shadow-sm transition-colors">
              Importar extrato agora
            </Link>
          </div>
        )}
      </section>
        </div>
        <div className="lg:col-span-1">
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-1">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <div key={k.label} className="rounded-2xl border border-line bg-card p-5 transition-colors hover:border-white/20">
              <div className={`inline-flex h-10 w-10 items-center justify-center rounded-lg ${k.bg}`}>
                <Icon size={20} className={k.cor} strokeWidth={2.25} />
              </div>
              <p className="mt-4 text-xs font-medium text-slate-400">{k.label}</p>
              <p className={`mt-1 font-mono text-2xl font-semibold tabular-nums ${k.destaque ? "text-amber-400" : "text-slate-100"}`}>{k.valor}</p>
              <p className="mt-1 text-xs text-slate-500">{k.nota}</p>
            </div>
          );
        })}
      </section>

        </div>
      </div>
    </main>
  );
}
