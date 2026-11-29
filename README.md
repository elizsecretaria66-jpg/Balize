# Balize — Conciliação Bancária e Gestão Financeira

```
backend/   API FastAPI + PostgreSQL (OFX, PDF, OCR, conciliação, relatórios)  → Render + Neon
frontend/  Next.js (App Router) + Tailwind                                    → Netlify
```

## Telas
Dashboard (KPIs, alertas, gráfico mensal) · Conciliação Automática (filtros, busca, vínculo manual, desfazer, exportar CSV) · Contas a Pagar e Receber · Gestão de Documentos · Relatórios (DRE, DFC, CSV) · Configurações (empresa, Plano de Contas, regras De/Para). Funciona no celular (menu lateral recolhível).

## Variáveis de ambiente

**Backend (Render)**

| Variável | Obrigatória | Para que serve |
|---|---|---|
| `DATABASE_URL` | sim | String de conexão do PostgreSQL (Neon). Aceita `postgres://` ou `postgresql://`. |
| `ADMIN_EMAIL` / `ADMIN_SENHA` | **sim, para o login por e-mail** | Login do administrador (só do dono). Com ele você entra, abre **Administração** no menu e cadastra cada cliente (e-mail + senha). Ligar essas variáveis já protege o site. |
| `CHAVE_SECRETA` | recomendada | Texto longo e aleatório que assina as sessões. |
| `SENHA_DE_ACESSO` | não | Se definida, o site passa a pedir essa senha. **Sem ela o acesso fica aberto.** |
| `CORS_ORIGINS` | não | Endereço do site (ex.: `https://balize.netlify.app`). Sem ela, qualquer site pode chamar a API. |
| `DIRETORIO_UPLOADS_COMPROVANTES` | não | Pasta dos comprovantes (padrão `/data/comprovantes`; no plano gratuito do Render é apagada a cada deploy). |

**Frontend (Netlify):** `NEXT_PUBLIC_API_URL` = endereço do backend, sem barra no final. Só vale depois de um novo deploy.

## Acesso por e-mail e senha (clientes)
1. Defina `ADMIN_EMAIL`, `ADMIN_SENHA` e `CHAVE_SECRETA` no Render (depois do deploy do site novo).
2. Entre no site com o e-mail/senha de administrador → menu **Administração** → cadastre o cliente (dados + e-mail + senha).
3. Passe o e-mail e a senha ao cliente. Senhas ficam guardadas só como hash; o painel permite redefinir, bloquear (efeito imediato) e excluir.
4. A tabela `Usuarios` é criada sozinha no primeiro boot do backend.
5. **Isolamento:** cada empresa pertence a um cliente. O cliente só lista, lê e altera as empresas dele — qualquer tentativa de acessar dados de outro devolve "não encontrado" (404). Quem cadastra a empresa fica como dono; empresas antigas (criadas antes desta versão) ficam **sem dono** e só o administrador as vê: em **Administração → Empresas e seus donos** escolha o cliente de cada uma.
6. O teste `tests/test_isolamento.py` simula dois clientes tentando invadir um ao outro e **falha se alguma rota nova for criada sem a verificação de dono**. Rode-o a cada mudança no backend.

## Checklist de segurança antes de vender
- Defina `CORS_ORIGINS` com o endereço do site (sem isso a API aceita chamadas de qualquer site).
- Defina `CHAVE_SECRETA` e use uma `ADMIN_SENHA` longa; **não** defina `SENHA_DE_ACESSO` (a senha única antiga é desligada quando o administrador está configurado).
- Senhas só ficam como hash (scrypt); bloqueio automático por 15 min após muitas tentativas erradas; cliente bloqueado/excluído perde o acesso na hora.
- Com acesso protegido, a documentação pública da API (`/docs`) fica desligada.
- Banco com backup automático (plano pago do Neon) e comprovantes em disco persistente (o plano gratuito do Render apaga os arquivos a cada deploy).
- Quem usa a conta do administrador deve ser só você: ela enxerga todos os clientes.

## Ordem segura de atualização
1. Suba **tudo de uma vez** no GitHub (um único commit = um único deploy; no Netlify cada deploy consome créditos).
2. Espere o Render e o Netlify terminarem.
3. **Só depois** defina `ADMIN_EMAIL`/`ADMIN_SENHA` (ou `SENHA_DE_ACESSO`) no Render. Se definir antes, o site antigo (sem tela de login) deixa de funcionar.
4. Defina também `CORS_ORIGINS`.

## Servidor "dormindo" (plano gratuito do Render)
Depois de ~15 min sem uso o backend dorme e a primeira chamada demora até 1 minuto. O site agora espera e tenta de novo sozinho. Para evitar o sono, crie um monitor gratuito (ex.: UptimeRobot) chamando `https://SEU-BACKEND.onrender.com/health` a cada 5 minutos.

## Testes automáticos
```bash
cd backend
python -m unittest discover -s tests -t . -v
```
Cobrem a leitura de extrato/comprovantes (inclui PDFs de exemplo em `tests/fixtures`), as regras de conciliação e a proteção por senha. Ao receber um extrato real que a leitura erre, adicione-o em `tests/fixtures` com um teste novo.

## Rodar localmente
```bash
cd backend && pip install -r requirements.txt   # + Tesseract instalado no sistema
export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/balize"
uvicorn app.main:app --reload                   # docs em http://localhost:8000/docs

cd frontend && npm install
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local && npm run dev
```

## Pontos de atenção
- Ainda não existe recuperação de senha por e-mail: o administrador redefine a senha do cliente no painel.
- Cada cliente enxerga só as próprias empresas, mas dentro de uma empresa todos os usuários ligados a ela têm o mesmo acesso (não há perfis como "só leitura").
- Leitura de PDF/OCR depende do layout de cada banco e comprovante. Fotos (PNG/JPG) dependem do Tesseract instalado (já incluso no `Dockerfile`).
- O plano gratuito do Neon tem pouca proteção de backup; para dados reais use plano pago ou exporte cópias.
