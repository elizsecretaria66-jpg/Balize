import type {
  Categoria,
  DashboardDados,
  Documento,
  DRE,
  Empresa,
  Lancamento,
  MesDFC,
  Regra,
  TransacaoBancaria,
  EmpresaAdmin,
  Usuario,
  UsuarioNovo,
  UploadComprovanteResponse,
  UploadExtratoResponse,
} from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ---------- Sessão (senha de acesso opcional) ----------
const CHAVE_TOKEN = "balize:token";
const CHAVE_PAPEL = "balize:papel";
export const EVENTO_SESSAO_EXPIRADA = "balize:sessao-expirada";

export function lerToken(): string | null {
  try {
    return typeof window !== "undefined" ? localStorage.getItem(CHAVE_TOKEN) : null;
  } catch {
    return null;
  }
}
const salvarToken = (t: string) => {
  try {
    localStorage.setItem(CHAVE_TOKEN, t);
  } catch {}
};
export function limparToken() {
  try {
    localStorage.removeItem(CHAVE_TOKEN);
    localStorage.removeItem(CHAVE_PAPEL);
  } catch {}
}

/** Papel guardado no login ("admin", "cliente"...). Só serve para mostrar/esconder menus: o servidor é quem barra. */
export function lerPapel(): string | null {
  try {
    return typeof window !== "undefined" ? localStorage.getItem(CHAVE_PAPEL) : null;
  } catch {
    return null;
  }
}

/** Pergunta ao servidor se o acesso exige senha. Falha se o servidor não responder. */
export async function statusAcesso(): Promise<{ protegido: boolean }> {
  const res = await fetch(`${API_BASE}/api/v1/auth/status`);
  if (!res.ok) throw new Error(`Erro ${res.status}`);
  return res.json();
}

export async function entrar(email: string, senha: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, senha }),
    });
  } catch {
    throw new Error("Não foi possível conectar ao servidor.");
  }
  if (!res.ok) {
    const erro = await res.json().catch(() => null);
    throw new Error(typeof erro?.detail === "string" ? erro.detail : "Não foi possível entrar.");
  }
  const dados = await res.json();
  salvarToken(dados.token ?? "");
  try {
    localStorage.setItem(CHAVE_PAPEL, dados.papel ?? "");
  } catch {}
}

async function req<T>(caminho: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  const token = lerToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${caminho}`, { ...init, headers });
  } catch {
    throw new Error("Não foi possível conectar ao servidor. Verifique se o backend está no ar.");
  }
  if (res.status === 401) {
    limparToken();
    if (typeof window !== "undefined") window.dispatchEvent(new Event(EVENTO_SESSAO_EXPIRADA));
    throw new Error("Sessão expirada. Entre novamente.");
  }
  if (!res.ok) {
    const erro = await res.json().catch(() => null);
    const detalhe = typeof erro?.detail === "string" ? erro.detail : null;
    throw new Error(detalhe ?? `Erro ${res.status} ao acessar o servidor.`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

const json = (metodo: string, corpo?: unknown): RequestInit => ({
  method: metodo,
  headers: { "Content-Type": "application/json" },
  body: corpo === undefined ? undefined : JSON.stringify(corpo),
});

const qs = (p: Record<string, string | undefined | null>) => {
  const s = new URLSearchParams();
  Object.entries(p).forEach(([k, v]) => v && s.set(k, v));
  return s.toString();
};

// ---------- Empresas / cadastros ----------
export const listarEmpresas = () => req<Empresa[]>("/api/v1/empresas");
export const criarEmpresa = (d: { nome: string; cnpj: string }) =>
  req<Empresa>("/api/v1/empresas", json("POST", d));
export const atualizarEmpresa = (id: string, d: { nome: string; cnpj: string }) =>
  req<Empresa>(`/api/v1/empresas/${id}`, json("PUT", d));
export const aplicarPlanoPadrao = (id: string) =>
  req<void>(`/api/v1/empresas/${id}/plano-padrao`, { method: "POST" });

export const listarCategorias = (empresaId: string) =>
  req<Categoria[]>(`/api/v1/plano-de-contas?empresa_id=${empresaId}`);
export const criarCategoria = (empresaId: string, d: Omit<Categoria, "id">) =>
  req<Categoria>(`/api/v1/plano-de-contas?empresa_id=${empresaId}`, json("POST", d));
export const excluirCategoria = (id: string) =>
  req<void>(`/api/v1/plano-de-contas/${id}`, { method: "DELETE" });

export const listarRegras = (empresaId: string) =>
  req<Regra[]>(`/api/v1/regras?empresa_id=${empresaId}`);
export const criarRegra = (empresaId: string, d: Omit<Regra, "id">) =>
  req<Regra>(`/api/v1/regras?empresa_id=${empresaId}`, json("POST", d));
export const excluirRegra = (id: string) =>
  req<void>(`/api/v1/regras/${id}`, { method: "DELETE" });

// ---------- Extratos / comprovantes / conciliação ----------
export async function uploadExtrato(arquivo: File, empresaId: string) {
  const fd = new FormData();
  fd.append("arquivo", arquivo);
  return req<UploadExtratoResponse>(`/api/v1/extratos/upload?empresa_id=${empresaId}`, {
    method: "POST",
    body: fd,
  });
}

export async function uploadComprovante(arquivo: File, empresaId: string) {
  const fd = new FormData();
  fd.append("arquivo", arquivo);
  return req<UploadComprovanteResponse>(`/api/v1/comprovantes/upload?empresa_id=${empresaId}`, {
    method: "POST",
    body: fd,
  });
}

export const processarConciliacao = (empresaId: string) =>
  req<{ conciliados: number; sugestoes: number; categorizados_automaticamente: number; sem_match: number }>(
    `/api/v1/conciliacao/processar-empresa/${empresaId}`,
    { method: "POST" }
  );

export const listarTransacoes = (empresaId: string) =>
  req<TransacaoBancaria[]>(`/api/v1/transacoes?empresa_id=${empresaId}`);
export const aprovarConciliacao = (id: string) =>
  req<TransacaoBancaria>(`/api/v1/transacoes/${id}/aprovar`, { method: "POST" });
export const limparTransacoes = (empresaId: string) =>
  req<void>(`/api/v1/transacoes?empresa_id=${empresaId}`, { method: "DELETE" });
export const limparDocumentos = (empresaId: string) =>
  req<void>(`/api/v1/documentos?empresa_id=${empresaId}`, { method: "DELETE" });
export const vincularComprovante = (id: string, documentoId: string) =>
  req<TransacaoBancaria>(`/api/v1/transacoes/${id}/vincular`, json("POST", { documento_id: documentoId }));
export const desfazerConciliacao = (id: string) =>
  req<TransacaoBancaria>(`/api/v1/transacoes/${id}/desfazer`, { method: "POST" });
export const excluirTransacao = (id: string) =>
  req<void>(`/api/v1/transacoes/${id}`, { method: "DELETE" });
export const categorizarTransacao = (id: string, categoriaId: string) =>
  req<TransacaoBancaria>(`/api/v1/transacoes/${id}/categorizar`, json("POST", { categoria_id: categoriaId }));

// ---------- Documentos ----------
export const listarDocumentos = (
  empresaId: string,
  f: { tipo_doc?: string; status?: string; data_inicio?: string; data_fim?: string } = {}
) => req<Documento[]>(`/api/v1/documentos?${qs({ empresa_id: empresaId, ...f })}`);
export const excluirDocumento = (id: string) =>
  req<void>(`/api/v1/documentos/${id}`, { method: "DELETE" });
export const reclassificarDocumento = (id: string, tipo_doc: string) =>
  req<Documento>(`/api/v1/documentos/${id}`, json("PATCH", { tipo_doc }));

// ---------- Lançamentos ----------
export const listarLancamentos = (empresaId: string) =>
  req<Lancamento[]>(`/api/v1/lancamentos?empresa_id=${empresaId}`);
export const criarLancamento = (
  empresaId: string,
  d: { tipo: string; descricao: string; valor: number; data_vencimento: string; categoria_id?: string | null }
) => req<Lancamento>(`/api/v1/lancamentos?empresa_id=${empresaId}`, json("POST", d));
export const baixarLancamento = (id: string) =>
  req<Lancamento>(`/api/v1/lancamentos/${id}/baixar`, { method: "POST" });
export const excluirLancamento = (id: string) =>
  req<void>(`/api/v1/lancamentos/${id}`, { method: "DELETE" });

// ---------- Dashboard / relatórios ----------
export const obterDashboard = (empresaId: string) =>
  req<DashboardDados>(`/api/v1/dashboard?empresa_id=${empresaId}`);
export const obterDRE = (empresaId: string, ini?: string, fim?: string) =>
  req<DRE>(`/api/v1/relatorios/dre?${qs({ empresa_id: empresaId, data_inicio: ini, data_fim: fim })}`);
export const obterDFC = (empresaId: string, ini?: string, fim?: string) =>
  req<{ meses: MesDFC[] }>(`/api/v1/relatorios/dfc?${qs({ empresa_id: empresaId, data_inicio: ini, data_fim: fim })}`);

// ---------- Painel administrativo (só o administrador) ----------
export const listarUsuarios = () => req<Usuario[]>("/api/v1/admin/usuarios");
export const criarUsuario = (d: UsuarioNovo) => req<Usuario>("/api/v1/admin/usuarios", json("POST", d));
export const editarUsuario = (id: string, d: Partial<Omit<Usuario, "id" | "criado_em" | "ultimo_acesso">> & { nova_senha?: string }) =>
  req<Usuario>(`/api/v1/admin/usuarios/${id}`, json("PATCH", d));
export const excluirUsuario = (id: string) => req<void>(`/api/v1/admin/usuarios/${id}`, { method: "DELETE" });
export const listarEmpresasAdmin = () => req<EmpresaAdmin[]>("/api/v1/admin/empresas");
export const definirDonoEmpresa = (empresaId: string, usuarioId: string | null) =>
  req<EmpresaAdmin>(`/api/v1/admin/empresas/${empresaId}`, json("PATCH", { usuario_id: usuarioId }));

// ---------- Conta do cliente ----------
export const trocarSenha = (senhaAtual: string, novaSenha: string) =>
  req<void>("/api/v1/auth/trocar-senha", json("POST", { senha_atual: senhaAtual, nova_senha: novaSenha }));
