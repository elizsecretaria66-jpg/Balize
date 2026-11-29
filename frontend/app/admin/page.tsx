"use client";

import { useCallback, useEffect, useState } from "react";
import { KeyRound, Trash2, UserCheck, UserX } from "lucide-react";
import { criarUsuario, definirDonoEmpresa, editarUsuario, excluirUsuario, lerPapel, listarEmpresasAdmin, listarUsuarios } from "@/lib/api";
import type { EmpresaAdmin, Usuario } from "@/lib/types";

const campo = "w-full rounded-lg border border-line px-3 py-2 text-sm";
const vazio = { nome: "", email: "", senha: "", telefone: "", documento: "", observacoes: "" };

function gerarSenha(): string {
  const letras = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const bytes = crypto.getRandomValues(new Uint32Array(12));
  return Array.from(bytes, (n) => letras[n % letras.length]).join("");
}

const dataBR = (iso: string | null) => (iso ? new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "—");

export default function PaginaAdmin() {
  const [admin, setAdmin] = useState<boolean | null>(null);
  const [usuarios, setUsuarios] = useState<Usuario[]>([]);
  const [empresas, setEmpresas] = useState<EmpresaAdmin[]>([]);
  const [form, setForm] = useState(vazio);
  const [erro, setErro] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);

  const carregar = useCallback(() => {
    listarUsuarios().then(setUsuarios).catch((e) => setErro(e.message));
    listarEmpresasAdmin().then(setEmpresas).catch((e) => setErro(e.message));
  }, []);

  useEffect(() => {
    const eh = lerPapel() === "admin";
    setAdmin(eh);
    if (eh) carregar();
  }, [carregar]);

  async function agir(fn: () => Promise<unknown>, msg: string) {
    setErro(null);
    setOk(null);
    try {
      await fn();
      setOk(msg);
      carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível concluir.");
    }
  }

  async function cadastrar(e: React.FormEvent) {
    e.preventDefault();
    setSalvando(true);
    setErro(null);
    setOk(null);
    try {
      await criarUsuario({
        nome: form.nome,
        email: form.email,
        senha: form.senha,
        telefone: form.telefone,
        documento: form.documento,
        observacoes: form.observacoes,
      });
      setOk(`Cliente cadastrado. Passe o e-mail ${form.email.trim().toLowerCase()} e a senha para ele — depois de salvar, a senha não aparece mais.`);
      setForm(vazio);
      carregar();
    } catch (err) {
      setErro(err instanceof Error ? err.message : "Não foi possível cadastrar.");
    } finally {
      setSalvando(false);
    }
  }

  function redefinirSenha(u: Usuario) {
    const nova = window.prompt(`Nova senha para ${u.nome} (mínimo 8 caracteres):`, gerarSenha());
    if (!nova) return;
    agir(() => editarUsuario(u.id, { nova_senha: nova }), `Senha de ${u.nome} redefinida. Nova senha: ${nova}`);
  }

  if (admin === null) return null;

  if (!admin) {
    return (
      <main className="mx-auto max-w-xl px-6 py-16 text-center">
        <h1 className="text-xl font-bold text-slate-100">Área restrita</h1>
        <p className="mt-2 text-sm text-slate-400">Esta página é só para o administrador do Balize.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl px-6 py-10">
      <header className="mb-8">
        <h1 className="text-2xl font-bold text-slate-100">Administração</h1>
        <p className="mt-1 text-sm text-slate-400">Cadastre quem comprou o Balize e defina o e-mail e a senha de acesso de cada cliente.</p>
      </header>

      {erro && <p className="mb-4 rounded-lg bg-rose-500/10 px-4 py-3 text-sm text-rose-400">{erro}</p>}
      {ok && <p className="mb-4 break-words rounded-lg bg-emerald-500/10 px-4 py-3 text-sm text-emerald-400">{ok}</p>}

      <form onSubmit={cadastrar} className="mb-8 grid grid-cols-1 gap-3 rounded-2xl border border-line bg-card p-5 md:grid-cols-2">
        <h2 className="text-sm font-semibold text-slate-200 md:col-span-2">Novo cliente</h2>
        <input required className={campo} placeholder="Nome do cliente / empresa" value={form.nome} onChange={(e) => setForm({ ...form, nome: e.target.value })} />
        <input required type="email" className={campo} placeholder="E-mail de acesso" autoComplete="off" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <div className="flex gap-2">
          <input required minLength={8} className={`${campo} font-mono`} placeholder="Senha (mín. 8 caracteres)" autoComplete="new-password" value={form.senha} onChange={(e) => setForm({ ...form, senha: e.target.value })} />
          <button type="button" onClick={() => setForm({ ...form, senha: gerarSenha() })} className="shrink-0 rounded-lg border border-line px-3 text-xs text-slate-300 hover:bg-white/5">
            Gerar
          </button>
        </div>
        <input className={campo} placeholder="Telefone / WhatsApp" value={form.telefone} onChange={(e) => setForm({ ...form, telefone: e.target.value })} />
        <input className={campo} placeholder="CPF ou CNPJ" value={form.documento} onChange={(e) => setForm({ ...form, documento: e.target.value })} />
        <input className={campo} placeholder="Observações (plano, data da compra...)" value={form.observacoes} onChange={(e) => setForm({ ...form, observacoes: e.target.value })} />
        <button disabled={salvando} className="rounded-lg btn-grad px-4 py-2 text-sm font-medium md:col-span-2 md:justify-self-end">
          {salvando ? "Salvando…" : "Cadastrar cliente"}
        </button>
      </form>

      <section className="overflow-x-auto rounded-2xl border border-line bg-card">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-line text-xs text-slate-400">
              <th className="px-4 py-3 font-medium">Cliente</th>
              <th className="px-4 py-3 font-medium">Contato</th>
              <th className="px-4 py-3 font-medium">Último acesso</th>
              <th className="px-4 py-3 font-medium">Situação</th>
              <th className="px-4 py-3 text-right font-medium">Ações</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {usuarios.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-400">Nenhum cliente cadastrado ainda.</td>
              </tr>
            )}
            {usuarios.map((u) => (
              <tr key={u.id}>
                <td className="px-4 py-3">
                  <p className="font-medium text-slate-100">{u.nome}</p>
                  <p className="text-xs text-slate-400">{u.email}</p>
                  {u.observacoes && <p className="mt-0.5 text-xs text-slate-500">{u.observacoes}</p>}
                </td>
                <td className="px-4 py-3 text-xs text-slate-400">
                  <p>{u.telefone ?? "—"}</p>
                  <p>{u.documento ?? "—"}</p>
                </td>
                <td className="px-4 py-3 text-xs text-slate-400">{dataBR(u.ultimo_acesso)}</td>
                <td className="px-4 py-3">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${u.ativo ? "bg-emerald-500/10 text-emerald-400" : "bg-rose-500/10 text-rose-400"}`}>
                    {u.ativo ? "Ativo" : "Bloqueado"}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <div className="flex justify-end gap-1">
                    <button title="Redefinir senha" onClick={() => redefinirSenha(u)} className="rounded-lg p-2 text-slate-400 hover:bg-white/5 hover:text-amber-400">
                      <KeyRound size={16} />
                    </button>
                    <button
                      title={u.ativo ? "Bloquear acesso" : "Liberar acesso"}
                      onClick={() => agir(() => editarUsuario(u.id, { ativo: !u.ativo }), u.ativo ? `${u.nome} bloqueado.` : `${u.nome} liberado.`)}
                      className="rounded-lg p-2 text-slate-400 hover:bg-white/5 hover:text-amber-400"
                    >
                      {u.ativo ? <UserX size={16} /> : <UserCheck size={16} />}
                    </button>
                    <button
                      title="Excluir cliente"
                      onClick={() => window.confirm(`Excluir ${u.nome}? Ele perde o acesso.`) && agir(() => excluirUsuario(u.id), `${u.nome} excluído.`)}
                      className="rounded-lg p-2 text-slate-400 hover:bg-rose-500/10 hover:text-rose-400"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="mt-8 overflow-x-auto rounded-2xl border border-line bg-card">
        <div className="border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-200">Empresas e seus donos</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Cada cliente só enxerga as empresas ligadas a ele. Empresas sem dono só aparecem para você.
          </p>
        </div>
        <table className="w-full text-left text-sm">
          <tbody className="divide-y divide-line">
            {empresas.length === 0 && (
              <tr>
                <td className="px-4 py-6 text-center text-slate-400">Nenhuma empresa cadastrada ainda.</td>
              </tr>
            )}
            {empresas.map((e) => (
              <tr key={e.id}>
                <td className="px-4 py-3">
                  <p className="font-medium text-slate-100">{e.nome}</p>
                  <p className="text-xs text-slate-400">{e.cnpj}</p>
                </td>
                <td className="px-4 py-3 text-right">
                  <select
                    value={e.usuario_id ?? ""}
                    onChange={(ev) => agir(() => definirDonoEmpresa(e.id, ev.target.value || null), `Dono de ${e.nome} atualizado.`)}
                    className="rounded-lg border border-line px-2 py-1.5 text-sm"
                  >
                    <option value="">Sem dono (só administrador)</option>
                    {usuarios.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.nome} · {u.email}
                      </option>
                    ))}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}
