"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { useEmpresa } from "@/lib/empresa-context";
import { lerPapel, lerToken, limparToken } from "@/lib/api";
import {
  LayoutDashboard,
  RefreshCw,
  Receipt,
  FolderClosed,
  BarChart3,
  Settings,
  ShieldCheck,
  Menu,
  X,
  type LucideIcon,
} from "lucide-react";

const ITENS_MENU: { href: string; label: string; icon: LucideIcon }[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/conciliacao", label: "Conciliação Automática", icon: RefreshCw },
  { href: "/contas-a-pagar-receber", label: "Contas a Pagar e Receber", icon: Receipt },
  { href: "/documentos", label: "Gestão de Documentos", icon: FolderClosed },
  { href: "/relatorios", label: "Relatórios Gerenciais", icon: BarChart3 },
  { href: "/configuracoes", label: "Configurações", icon: Settings },
];

function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-amber-500 to-orange-600 shadow-sm">
        <div className="h-3.5 w-3.5 rotate-45 rounded-[3px] bg-white/90" />
      </div>
      <span className="text-lg font-bold tracking-tight text-slate-100">Balize</span>
    </div>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const { empresa, empresas, trocar } = useEmpresa();
  const [aberto, setAberto] = useState(false);
  const [comSenha, setComSenha] = useState(false);
  const [ehAdmin, setEhAdmin] = useState(false);

  useEffect(() => {
    setAberto(false); // fecha o menu ao trocar de página (celular)
  }, [pathname]);

  useEffect(() => {
    setComSenha(!!lerToken());
    setEhAdmin(lerPapel() === "admin");
  }, []);

  function sair() {
    limparToken();
    window.location.reload();
  }

  return (
    <>
      {/* Barra superior (só no celular) */}
      <header className="flex items-center justify-between border-b border-line bg-card px-4 py-3 md:hidden">
        <Logo />
        <button
          aria-label="Abrir menu"
          onClick={() => setAberto(true)}
          className="rounded-lg p-2 text-slate-300 hover:bg-white/5"
        >
          <Menu size={22} />
        </button>
      </header>

      {aberto && <div className="fixed inset-0 z-30 bg-black/30 md:hidden" onClick={() => setAberto(false)} />}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col overflow-y-auto border-r border-line bg-card px-4 py-6 transition-transform md:sticky md:top-0 md:h-screen md:shrink-0 md:translate-x-0 ${
          aberto ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="mb-8 flex items-center justify-between px-2">
          <Logo />
          <button
            aria-label="Fechar menu"
            onClick={() => setAberto(false)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-white/5 md:hidden"
          >
            <X size={20} />
          </button>
        </div>

        <nav className="flex flex-col gap-1">
          {[...ITENS_MENU, ...(ehAdmin ? [{ href: "/admin", label: "Administração", icon: ShieldCheck }] : [])].map((item) => {
            const ativo = pathname === item.href || pathname?.startsWith(item.href + "/");
            const Icon = item.icon;

            return (
              <Link
                key={item.href}
                href={item.href}
                className={`relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  ativo
                    ? "bg-amber-500/10 text-amber-400"
                    : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
                }`}
              >
                {ativo && (
                  <span className="absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-amber-500" />
                )}
                <Icon size={18} strokeWidth={2} className={ativo ? "text-amber-400" : "text-slate-500"} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="mt-auto border-t border-line px-2 pt-4">
          <p className="text-xs text-slate-500">Empresa</p>
          {empresas.length > 1 ? (
            <select
              value={empresa.id}
              onChange={(e) => trocar(e.target.value)}
              className="mt-1 w-full rounded-lg border border-line px-2 py-1.5 text-sm text-slate-200"
            >
              {empresas.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.nome}
                </option>
              ))}
            </select>
          ) : (
            <p className="mt-1 truncate text-sm font-medium text-slate-200">{empresa.nome}</p>
          )}
          {comSenha && (
            <button onClick={sair} className="mt-3 text-xs text-slate-500 hover:text-rose-400">
              Sair
            </button>
          )}
        </div>
      </aside>
    </>
  );
}
