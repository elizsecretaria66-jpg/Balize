"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { EVENTO_SESSAO_EXPIRADA, entrar, lerToken, statusAcesso } from "@/lib/api";

type Estado = "conectando" | "erro" | "login" | "ok";

const TENTATIVAS = 12; // 12 x 5s = 1 minuto (o plano gratuito "dorme" quando fica parado)
const INTERVALO_MS = 5000;

const caixa = "mx-auto mt-24 w-full max-w-md rounded-2xl border border-line bg-card p-8 shadow-sm";

function Marca() {
  return (
    <div className="mb-6 flex items-center gap-2.5">
      <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-amber-500 to-orange-600 shadow-sm">
        <div className="h-3.5 w-3.5 rotate-45 rounded-[3px] bg-white/90" />
      </div>
      <span className="text-lg font-bold tracking-tight text-slate-100">Balize</span>
    </div>
  );
}

function Chevrons({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M4 5l8 6 8-6" />
      <path d="M4 12l8 6 8-6" />
    </svg>
  );
}

function LogoLogin() {
  return (
    <div className="flex items-start gap-1">
      <span className="text-6xl font-extrabold leading-none tracking-tight text-black">Balize</span>
      <Chevrons className="mt-1 h-7 w-7 text-[#e8a317]" />
    </div>
  );
}

/** Arte decorativa em tons de ouro/preto, com um cartão no centro (só visual). */
function PainelDourado() {
  return (
    <div className="relative h-full min-h-[480px] overflow-hidden rounded-2xl bg-[#e8a317]">
      <svg viewBox="0 0 600 600" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full" aria-hidden>
        <rect width="600" height="600" fill="#e8a317" />
        <rect x="300" y="0" width="150" height="150" fill="#111" />
        <rect x="0" y="300" width="150" height="150" fill="#111" />
        <rect x="450" y="450" width="150" height="150" fill="#111" />
        <circle cx="75" cy="75" r="75" fill="#f7d774" />
        <circle cx="225" cy="225" r="75" fill="#8a5a0a" />
        <path d="M150 0 A150 150 0 0 1 300 150 L150 150 Z" fill="#f5c430" />
        <path d="M0 450 C100 380 200 520 300 450 L300 600 L0 600 Z" fill="#111" />
        <path d="M300 300 C380 240 460 360 600 280 L600 450 L300 450 Z" fill="#f7d774" />
        <path d="M450 0 C500 80 560 40 600 100 L600 0 Z" fill="#111" />
        <path d="M0 150 C60 120 100 200 150 160 L150 300 L0 300 Z" fill="#f5c430" />
        <g fill="#111" opacity="0.9">
          <rect x="335" y="95" width="14" height="40" />
          <rect x="357" y="75" width="14" height="60" />
          <rect x="379" y="55" width="14" height="80" />
        </g>
        <g stroke="#111" strokeWidth="5" fill="none" strokeLinecap="round" strokeLinejoin="round">
          <path d="M60 520 L110 470 L150 495 L215 430" />
          <path d="M470 560 L520 510 L560 530 L590 480" />
        </g>
        <circle cx="215" cy="430" r="9" fill="#111" />
        <circle cx="590" cy="480" r="9" fill="#111" />
      </svg>

      <div className="absolute left-1/2 top-1/2 w-[58%] max-w-[340px] -translate-x-1/2 -translate-y-1/2 rounded-2xl bg-gradient-to-br from-[#d9a93a] to-[#8a6a1d] p-5 shadow-2xl shadow-black/50">
        <Chevrons className="ml-auto h-5 w-5 text-[#111]" />
        <div className="mt-8 h-7 w-9 rounded-md border border-black/25 bg-black/10" />
        <p className="mt-6 text-2xl font-extrabold tracking-wide text-[#111]">BALIZE</p>
      </div>
    </div>
  );
}

/**
 * Antes de mostrar o app: acorda o servidor (com novas tentativas automáticas) e,
 * se o acesso estiver protegido por senha, mostra a tela de login.
 */
export function AuthGate({ children }: { children: React.ReactNode }) {
  const [estado, setEstado] = useState<Estado>("conectando");
  const [tentativa, setTentativa] = useState(1);
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [esqueci, setEsqueci] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const execucao = useRef(0);

  const verificar = useCallback(async () => {
    const minha = ++execucao.current;
    setEstado("conectando");
    for (let i = 1; i <= TENTATIVAS; i++) {
      setTentativa(i);
      try {
        const { protegido } = await statusAcesso();
        if (minha !== execucao.current) return;
        setEstado(protegido && !lerToken() ? "login" : "ok");
        return;
      } catch {
        if (minha !== execucao.current) return;
        if (i < TENTATIVAS) await new Promise((r) => setTimeout(r, INTERVALO_MS));
      }
    }
    if (minha === execucao.current) setEstado("erro");
  }, []);

  useEffect(() => {
    verificar();
    return () => {
      execucao.current++;
    };
  }, [verificar]);

  useEffect(() => {
    const aoExpirar = () => setEstado("login");
    window.addEventListener(EVENTO_SESSAO_EXPIRADA, aoExpirar);
    return () => window.removeEventListener(EVENTO_SESSAO_EXPIRADA, aoExpirar);
  }, []);

  async function submeter(e: React.FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setErro(null);
    try {
      await entrar(email, senha);
      setSenha("");
      setEstado("ok");
    } catch (err) {
      setErro(err instanceof Error ? err.message : "Não foi possível entrar.");
    } finally {
      setEnviando(false);
    }
  }

  if (estado === "ok") return <>{children}</>;

  if (estado === "login") {
    return (
      <div className="flex min-h-screen bg-black text-slate-100">
        {/* Coluna do formulário */}
        <div className="flex w-full flex-col lg:w-[46%]">
          <div className="rounded-br-[2.5rem] bg-white px-8 pb-10 pt-12 sm:px-14">
            <LogoLogin />
          </div>

          <form onSubmit={submeter} className="flex flex-1 flex-col px-8 pt-10 sm:px-14">
            <label htmlFor="login-email" className="text-sm text-slate-200">E-mail</label>
            <input
              id="login-email"
              type="email"
              autoFocus
              required
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="E-mail"
              className="mt-2 w-full rounded-full border border-[#f5c430]/70 bg-[#2a2a2a] px-5 py-3 text-sm text-slate-100"
            />

            <label htmlFor="login-senha" className="mt-5 text-sm text-slate-200">Senha</label>
            <input
              id="login-senha"
              type="password"
              required
              autoComplete="current-password"
              value={senha}
              onChange={(e) => setSenha(e.target.value)}
              placeholder="Senha"
              className="mt-2 w-full rounded-full border border-white/10 bg-[#2a2a2a] px-5 py-3 text-sm text-slate-100"
            />

            {erro && <p className="mt-4 text-sm text-rose-400">{erro}</p>}

            <button
              disabled={enviando}
              className="mt-6 w-full rounded-full bg-[#f5c430] px-4 py-3 text-sm font-semibold text-black transition-[filter] hover:brightness-110 disabled:opacity-60"
            >
              {enviando ? "Entrando…" : "Entrar"}
            </button>

            <button
              type="button"
              onClick={() => setEsqueci((v) => !v)}
              className="mt-5 self-center text-sm text-[#f5c430] hover:underline"
            >
              Esqueci minha senha
            </button>
            {esqueci && (
              <p className="mt-3 text-center text-xs text-slate-400">
                Para redefinir sua senha, fale com o administrador do Balize.
              </p>
            )}

            <div className="mt-auto flex items-center justify-between gap-4 pb-8 pt-12 text-xs text-slate-400">
              <span className="flex gap-6">
                <span>Privacidade</span>
                <span>Termos</span>
              </span>
              <span className="hidden text-right sm:block">Conectando sua empresa ao futuro financeiro.</span>
            </div>
          </form>
        </div>

        {/* Painel decorativo (some no celular) */}
        <div className="hidden flex-1 p-4 lg:block">
          <PainelDourado />
        </div>
      </div>
    );
  }

  if (estado === "erro") {
    return (
      <div className={`${caixa} mx-4 sm:mx-auto`}>
        <Marca />
        <h1 className="text-lg font-semibold text-slate-100">Não foi possível conectar</h1>
        <p className="mt-2 text-sm text-slate-400">
          O servidor não respondeu depois de 1 minuto. Verifique se o backend está no ar e tente de novo.
        </p>
        <button
          onClick={verificar}
          className="mt-5 rounded-lg btn-grad px-4 py-2 text-sm font-medium"
        >
          Tentar novamente
        </button>
      </div>
    );
  }

  return (
    <div className={`${caixa} mx-4 sm:mx-auto`}>
      <Marca />
      <div className="flex items-center gap-3">
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-amber-500 border-r-transparent" />
        <p className="text-sm font-medium text-slate-100">Conectando ao servidor…</p>
      </div>
      {tentativa > 1 && (
        <p className="mt-3 text-xs text-slate-400">
          O servidor estava em repouso e está acordando (plano gratuito). Pode levar até 1 minuto. Tentativa{" "}
          {tentativa} de {TENTATIVAS}.
        </p>
      )}
    </div>
  );
}
