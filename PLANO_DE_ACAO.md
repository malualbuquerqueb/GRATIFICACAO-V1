# Plano de Ação — SGGD (Gratificação por Desempenho / SESAU)

> Análise de lacunas da branch `integracao/login-normativa` e plano de convergência com `origin/deploy/aws`.
> Data da análise: 28/11/2026. Nenhum arquivo de código foi alterado; nenhum merge, rebase ou commit foi feito.

**Aviso sobre testes:** as contagens de testes deste documento foram obtidas por busca estática (`def test_`) e **não foram executadas**. A suíte não roda localmente: não há Postgres local e a `.venv` não tem `psycopg`. A validação real será feita na pipeline (CodeBuild, fase FF4 do `buildspec-backend.yml`).

**Responsáveis:** testes de backend e front com o **Matheus**; infra e pipeline com a **Maria Julia**; funcionalidades com o **time de código**.

---

## 1. Resumo executivo

1. A `integracao/login-normativa` tem 4 dos 9 módulos com código real: acesso, cadastro e auditoria estão prontos, e normativa está em andamento. Coleta, apuração, recurso, publicação e pagamento são stubs vazios.
2. Fora login, cadastro, auditoria e normativa, o front usa mock: Preenchimento, Validação, Fechamento e Dashboard rodam sobre o `AppContext`, inclusive o cálculo de pontos.
3. Na análise, `integracao/login-normativa` não tinha os artefatos de nuvem: Dockerfile, health, OTel e buildspecs estavam em `origin/deploy/aws`, que já roda no ECS. A convergência era pequena (11 arquivos, +279/-14), com conflito só em `backend/sggd/urls.py`, e já está feita em `develop`.
4. O `lint-imports` **quebra** hoje nesta branch, por dois imports feitos em testes, e o `django-ratelimit` falta no `requirements.txt`. A branch de deploy resolve os dois. A pipeline também não descobre `testes_login.py`.
5. Higiene: há 884 arquivos de `node_modules/` versionados na raiz e não existe `.gitignore` na raiz. Nenhum segredo real está versionado.
6. P0 imediato: a convergência já foi feita em `develop` (merge de `origin/deploy/aws`). Falta deixar a pipeline verde, levar para `deploy/aws` e depois para `main`, e trocar a origem da CodePipeline para `main`.
7. Em paralelo, P0 funcional: ciclo, coleta e apuração, nessa ordem. Recurso, publicação e pagamento são P1, e o pagamento depende do formato da integração com a folha.
8. Há cerca de 25 regras de negócio que o código não responde, listadas na seção 6. Elas precisam de decisão do grupo antes da implementação de coleta, apuração, recurso e pagamento.

---

## 2. Matriz de status funcional

| # | Item | Status | Evidência | Observação |
|---|------|--------|-----------|------------|
| 1 | Login e controle de acesso por perfil com escopo por unidade | **Parcial** | `backend/apps/acesso/views_auth.py`: `csrf` (L17-19), `login_view` (L24-74, `@ratelimit` 5/min), `me` (L91-100), `logout_view` (L103-108). Grupos Técnico, Configurador, CAM/SECOGE e Avaliado nas migrations `acesso/0002`, `0004` e `0006`. Escopo em `backend/apps/cadastro/escopo.py` (`Escopo` L34-78, `escopo_do_request` L92-110). | Backend completo, com sessão Django e CSRF. O front mapeia mal os perfis (`frontend/src/context/AppContext.tsx` L93-110): Avaliado vira `gestor`, coordenador não é distinguido e Técnico é ignorado. `/usuarios-permissoes` só libera superuser (`frontend/src/utils/permissoes.ts` L4-10), mas a Sidebar mostra o item para configurador e seab. |
| 2 | Cadastros básicos (distritos, unidades, servidores/avaliados) | **Concluído** | `backend/apps/cadastro/models.py`: `Distrito`, `Unidade`, `Avaliado`. Rotas `/api/distritos/`, `/api/unidades/`, `/api/usuarios/`, `/api/vinculos/` e `/api/cadastro/importar/`. Tela `UsuariosPermissoes.tsx` via API. | Não existe model de **cargo**: ele aparece só como texto em `RegraCalculo`, e `Avaliado` não tem o campo. |
| 3 | Normativa: indicadores e regras de cálculo configuráveis | **Parcial (em andamento)** | `backend/apps/normativa/`: models `Normativa`, `Competencia`, `Indicador` e `RegraCalculo`; services com 744 linhas; rotas em `/api/normativa/`; `interface.py` com `regras_para_apuracao` (L94) e `indicadores_para_coleta` (L110). Front em `ConfiguracaoIndicadores.tsx` e `components/normativa/*` via API. | Regras só têm GET e POST. Normativa e competência não têm edição. `Competencia` não tem status. `Indicadores.tsx` está sem rota. O grupo precisa confirmar o que falta. |
| 4 | ~~Ciclo de avaliação (abertura, lançamento, encerramento)~~ | ~~**Não iniciado**~~ | `backend/apps/coleta/models.py` e `backend/apps/apuracao/models.py` vazios; `apuracao/urls.py`, `api.py`, `services.py` e `serializers.py` vazios. A permissão `encerrar_ciclo` existe, mas sem código. | O front tem um protótipo **em mock** (`AppContext.tsx` L127-130 e L501-639), nas telas Preenchimento, Validação e Fechamento. |
| 5 | ~~Cálculo da gratificação aplicando a normativa~~ | ~~**Não iniciado**~~ | `apuracao/services.py` vazio. A normativa expõe as regras (`regras_para_apuracao`, `soma_pesos_de_primeiro_nivel` em `normativa/interface.py` L162) e o texto `ORIENTACAO_CALCULO` (`normativa/models.py` L44-57). | O cálculo hoje está **no front** (`AppContext.tsx` L549-550, `min(valor/meta, 1) × peso`). Precisa ir para o backend. |
| 6 | Relatórios, exportação e consulta pelo servidor | **Não iniciado** | `backend/apps/publicacao/` é stub. A permissão `consultar_propria_pontuacao` existe sem código. Só há **importação** de CSV (`normativa/services.py`, `importar_indicadores`). | Não há tela de consulta para o servidor nem exportação. |
| 7 | Auditoria das operações sensíveis | **Concluído** (escopo atual) | `backend/apps/auditoria/models.py` (`RegistroAuditoria`), `/api/auditoria/` exigindo `consultar_auditoria` (`auditoria/views.py` L53-54), escopo por unidade e distrito (L60-69). É chamada por `cadastro.services` e `normativa.services` via `auditoria.interface.registrar`. Tela `Auditoria.tsx` via API. | Cada módulo novo precisa chamar `registrar`. Os FKs por string para `cadastro.Unidade` e `Distrito` (`auditoria/models.py` L41-55) contornam a regra de comunicar só por interface. |
| 8 | Recurso (análise de recursos) | **Não iniciado** | `backend/apps/recurso/` é stub. As permissões `apresentar_recurso` e `julgar_recurso` existem sem código. | Não há tela nem mock. |
| 9 | Pagamento (envio para a folha) | **Não iniciado** | `backend/apps/pagamento/` é stub. A permissão `enviar_resultado_folha` existe sem código. | O formato da integração ainda está a confirmar. |
| 10 | Deploy, pipeline e observabilidade | **Convergido** (em `develop`) | Dockerfile, `health.py`, `observability.py`, `buildspec-backend.yml` e `buildspec-frontend.yml` entraram no merge de `origin/deploy/aws`. | A convergência está **feita**. Pipeline e deploy no ECS continuam na seção 4. |

**Perfis existentes.** O backend tem os grupos Django `Técnico`, `Configurador`, `CAM/SECOGE` e `Avaliado`, criados na migration `acesso/0002`. O front tem `gestor`, `coordenador`, `seab` e `configurador`, definidos em `frontend/src/data/mockData.ts`.

---

## 3. Lacunas detalhadas

### 3.1 Funcionalidades

**Apps e estado**

| App | Models | Migrations | Rotas montadas em `sggd/urls.py` | Testes (contados, não executados) |
|-----|--------|------------|----------------------------------|-----------------------------------|
| acesso | `Usuario`, `Operacao` (catálogo de permissões, `managed=False`) | 0001-0006 | `api/auth/` | 26 em `tests.py` e 6 em `testes_login.py`, que **não é descoberto** |
| cadastro | `Distrito`, `Unidade`, `Avaliado` | 0001-0002 | `api/` | 43 |
| auditoria | `RegistroAuditoria` | 0001-0003 | `api/` | 12 |
| normativa | `Normativa`, `Competencia`, `Indicador`, `RegraCalculo` | 0001 | `api/normativa/` | 30 |
| coleta, apuracao, recurso, publicacao, pagamento | vazios | nenhuma | nenhuma | 0 (só o stub do Django) |

**Lacunas por módulo pendente:** ver as tarefas B0 a B6 na seção 5. O fluxo de status (Rascunho → Enviado → Em revisão/Devolvido → Validado → Fechado) existe só no tipo `StatusIndicador` (`frontend/src/types/index.ts` L12-18) e nas funções do `AppContext`.

### 3.2 Integração front ↔ back

| Tela / componente | Fonte de dados | Evidência |
|-------------------|----------------|-----------|
| Login | API (`/api/auth/login/`, `/me/`) | `AppContext.tsx` L147-173 e L461-474 |
| UsuariosPermissoes | API (cadastro) | `api.ts`: `listarUnidades`, `criarUsuario` e outras |
| Auditoria | API (`/api/auditoria/`) | `AppContext.tsx` L227 |
| ConfiguracaoIndicadores e `components/normativa/*` | API (`/api/normativa/*`) | `ConfiguracaoIndicadores.tsx` L251-255 |
| **Preenchimento** | **Mock** | `registros`, `salvarRascunho`, `enviarParaRevisao` |
| **Validação** | **Mock** | `validarRegistro`, `solicitarCorrecao`, `devolverRegistro` |
| **Fechamento** | **Mock** | `competencias`, `fecharCompetencia`, `ETAPAS` fixas |
| **Dashboard** | **Mock** | `registros`, `competencias` |
| IndicadorDetalhes | Mock e cadastro via API | `INDICADORES_CATALOGO` |

**Autenticação ponta a ponta.** Usa sessão Django mais CSRF:
- o front busca o token em `GET /api/auth/csrf/` e o envia no header `X-CSRFToken`, com `credentials: 'same-origin'` (`frontend/src/services/api.ts` L77-117);
- `RotaProtegida` verifica a sessão uma vez, no carregamento;
- **não há interceptor de 401**: se a sessão expira, as telas falham em silêncio. Por exemplo, o cadastro fica vazio (`AppContext.tsx` L201-206).

**URL da API.** `BASE = '/api'` fixo (`api.ts` L18) é a escolha **correta e mantida**. Em produção, o CloudFront tem behaviors `/api/*`, `/admin/*` e `/static/*` para o ALB, e em dev o proxy do `frontend/vite.config.ts` (L9-11) aponta para `127.0.0.1:8000`.

**CORS.** Não é necessário, porque front e API ficam na mesma origem. O `django-cors-headers` não está instalado, e está correto.

**Erros e permissões na UI.**
- A classe `ErroApi` (`api.ts` L33-54) não diferencia 401, 403, 429 e 500. Só a Auditoria e os formulários da normativa tratam o 403.
- O `Login.tsx` (L23-24) mostra um erro genérico.
- A Sidebar filtra itens por permissão e por perfil, mas o link `/indicadores` não tem rota, e o item `/usuarios-permissoes` é inconsistente com a rota.

### 3.3 Testes e qualidade

- **Organização dos testes:** um arquivo por app. `acesso/tests.py` cobre usuário, papéis, `ExigePermissao` e rate limit, mas **não** o fluxo HTTP de login. Esse fluxo está em `backend/apps/acesso/testes_login.py`, que fica fora do padrão de descoberta `test*.py`: a pipeline não roda esses 6 testes. O front não tem framework de teste (`frontend/package.json` sem script `test`).
- **import-linter:** rodado com `lint-imports --no-cache`, deu **2 contratos mantidos e 1 quebrado**. Os dois imports que quebram são `apps.cadastro.tests -> apps.acesso.autenticacao` (L305) e `apps.auditoria.tests -> apps.cadastro.models` (L8). O contrato de independência usa `modules = apps.*`, então **cobre os 9 apps**. Ele não detecta FKs por string entre models.
- **Migrations:** `makemigrations --check --dry-run` respondeu **"No changes detected"**. Os models estão consistentes com as migrations.
- **TODO e WIP:** não há marcadores TODO, FIXME ou WIP. Há trechos marcados como provisórios em `backend/sggd/settings.py` L136 e L142 (a autenticação por perfil simulado está comentada) e em `apps/acesso/autenticacao.py`.
- **Código morto:**
  - `apuracao/urls.py`, `api.py`, `services.py` e `serializers.py` vazios;
  - página `Indicadores.tsx` sem rota;
  - `src/assets/hero.png`, `react.svg` e `vite.svg` sem uso, e `App.css` não importado;
  - `VIGENCIAS` e `AUDITORIA_INICIAL` em `mockData.ts`;
  - o ramo `fonteCadastro === 'mock'`, que nunca é atingido;
  - import duplicado de `ExigePermissao` em `auditoria/views.py` (L3 e L6);
  - código de perfil simulado comentado em `Header.tsx`, `api.ts` e `AppContext.tsx`.
- **Dependência faltando:** `django-ratelimit` é importado em `views_auth.py` (L9) mas não está em `backend/requirements.txt`.

### 3.4 Higiene do repositório

| Item | Situação |
|------|----------|
| `node_modules/` na **raiz** | **Versionado: 884 arquivos**, sem `package.json` e sem `.gitignore` na raiz. Remover do índice. |
| `frontend/node_modules` | Ignorado por `frontend/.gitignore` |
| `backend/.venv` | Ignorado por `backend/.gitignore` |
| `backend/db.sqlite3` | Ignorado. É um resto local, porque o projeto usa Postgres. |
| `.env` | Não existe arquivo `.env`, e `backend/.gitignore` o ignora. |
| Credenciais expostas | **Nenhum segredo real.** Há placeholders em `backend/.env.example` (`DJANGO_SECRET_KEY=<SEGREDO>`, `POSTGRES_PASSWORD=<SEGREDO>`) e senhas de teste nos `tests.py` (`<SEGREDO>`). Na branch de deploy, `buildspec-backend.yml` usa `POSTGRES_PASSWORD=<SEGREDO>` só para o Postgres efêmero da CI. |
| `backend/.env.example` | Desatualizado: tem `SGGD_PERFIL_SIMULADO=1` e cita um seletor de perfil que não existe mais. |

---

## 4. Plano de convergência com o deploy

**Status: feita.** A base é `develop`. O merge de `origin/deploy/aws` já está nela, com as rotas `api/normativa/`, `health/` e `observability-check/` em `backend/sggd/urls.py`. Pipeline, PR para `deploy/aws`, `main` e a troca da CodePipeline seguem pendentes.

### 4.1 Diferenças (`git diff integracao/login-normativa...origin/deploy/aws --stat`)

Registro da comparação que entrou na convergência. O resultado já está em `develop`.

Merge-base: `ec208d0`. São 5 commits exclusivos do deploy (`c681b70`, `a14381e`, `46e32bb`, `3362480`, `7987a7b`), totalizando **11 arquivos, +279/-14**. Do lado da integração, desde o merge-base, são 35 arquivos, +5642/-118. A `main` está em `c643fd3` e tem só o esqueleto do projeto.

### 4.2 O que trazer da branch de deploy

| Artefato | Arquivo | Conteúdo |
|----------|---------|----------|
| Imagem | `backend/Dockerfile`, `backend/.dockerignore` | `python:3.12-slim` (ECR público), usuário não-root, `collectstatic` e `CMD` com `migrate` + `opentelemetry-instrument gunicorn` |
| Ambiente local | `backend/docker-compose.yml` | Postgres 16 e backend com OTel no console |
| Settings por variável de ambiente | `backend/sggd/settings.py` | `_bool_env`, `_lista_env`, WhiteNoise, `STATIC_ROOT`, `CONN_MAX_AGE`, SSL opcional do banco, cookies seguros, proxy header opcional, `SECURE_SSL_REDIRECT` e HSTS por variável, `CSRF_TRUSTED_ORIGINS` por variável |
| Health check | `backend/sggd/health.py` e rota `health/` | Resposta JSON fixa (não testa o banco) |
| Diagnóstico | `backend/sggd/observability.py` e rota `observability-check/` | `SELECT 1`, só com `DEBUG` (404 em produção) |
| Dependências | `backend/requirements.txt` | gunicorn, whitenoise, OTel (api, sdk, exporter-otlp, distro, instrumentações django/psycopg/requests), **django-ratelimit** e DRF 3.18.2 |
| Fitness function | `backend/.importlinter` | Ignora `apps.*.tests -> apps.**` |
| Pipeline | `buildspec-backend.yml` | FF1 `lint-imports`, FF2 bandit, FF3 pip-audit, FF4 testes com cobertura ≥ `COV_MIN=50`, build, FF5 trivy, push no ECR e `imagedefinitions.json` |
| Pipeline | `buildspec-frontend.yml` | `npm ci`, FF6 `npm audit` e `npm run build` (artefato `frontend/dist`) |
| Front em produção | — | Nada a trazer: `BASE='/api'` e os behaviors do CloudFront já resolvem |

### 4.3 Conflitos esperados

| Arquivo | Conflito? | Resolução |
|---------|-----------|-----------|
| `backend/sggd/urls.py` | **Sim**. Os dois lados mexem na mesma linha final da lista. | Manter as três rotas: `api/normativa/`, `health/` e `observability-check/`, mais os imports de `health` e `observability_check`. |
| `backend/sggd/settings.py` | Não. Só mudou no deploy. | Aceitar a versão do deploy. |
| `backend/requirements.txt` | Não. Só mudou no deploy. | Aceitar. Ele resolve o `django-ratelimit` que faltava. |
| `backend/.importlinter` | Não. | Aceitar e depois restringir (tarefa A7). |
| `.env.example` | Não. Não mudou no deploy. | Atualizar depois do merge (tarefa A2). |
| `frontend/vite.config.ts` | Não. | — |
| Migrations | Não há divergência: o deploy não criou nenhuma. | Ao subir, o `CMD` aplica `normativa/0001` e `auditoria/0003` (RenameField e AddField). Com **1 task no ECS** não há concorrência no `migrate`. Fazer snapshot do RDS antes. |

O conflito de `backend/sggd/urls.py` foi resolvido no merge em `develop`.

**Risco de compatibilidade:** o deploy sobe o DRF de 3.16 para 3.18.2. O código da normativa foi escrito com o 3.16, então a FF4 em `develop` é obrigatória.

### 4.4 Pendências conhecidas da infra e da pipeline

1. **Exceção do import-linter muito ampla.** `apps.*.tests -> apps.**` libera qualquer import em teste. Duas saídas:
   - substituir pelas duas exceções conhecidas, `apps.cadastro.tests -> apps.acesso.autenticacao` e `apps.auditoria.tests -> apps.cadastro.models`;
   - ou refatorar esses testes para usar `acesso.interface` e `cadastro.interface` e remover a exceção.

   Em qualquer caso, trocar `unmatched_ignore_imports_alerting = none` por `error`, para que exceções obsoletas apareçam.
2. **`COV_MIN` em 50%.** Subir em degraus conforme os módulos forem entregues: 60% depois de coleta e apuração, 70% depois de recurso e publicação. Nunca abaixo do valor medido no último build verde.
3. **`/health/` e `ALLOWED_HOSTS`.** Conferido no `settings.py` da `origin/deploy/aws`: o `/health/` **não** responde antes da validação de `ALLOWED_HOSTS`.
   - Ele é uma rota comum e passa por `SecurityMiddleware`, `WhiteNoiseMiddleware`, `SessionMiddleware` e `CommonMiddleware`. O `CommonMiddleware` chama `request.get_host()`.
   - O health check do ALB envia o IP privado da task no header `Host`. Se `DJANGO_ALLOWED_HOSTS` for restringido ao domínio, o health check recebe 400 (`DisallowedHost`) e o ECS derruba a task.
   - Correção: um middleware próprio no **topo** de `MIDDLEWARE` que responda `/health/` sem chamar `get_host()`. Só depois restringir `DJANGO_ALLOWED_HOSTS` ao domínio do CloudFront e ao DNS do ALB.

### 4.5 Variáveis de ambiente (configuração manual na task definition `sggd-backend`)

Não há IaC: toda variável nova precisa ser adicionada manualmente no console.

**Já existem e não entram como novas:** `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `PGCONNECT_TIMEOUT`, `OTEL_SERVICE_NAME`, `OTEL_TRACES_EXPORTER`, `OTEL_METRICS_EXPORTER`, `OTEL_LOGS_EXPORTER`, `OTEL_PYTHON_LOGGING_AUTO_INSTRUMENTATION_ENABLED`, `OTEL_EXPORTER_OTLP_ENDPOINT` (EC2 com grafana/otel-lgtm), `OTEL_EXPORTER_OTLP_PROTOCOL` e `OTEL_RESOURCE_ATTRIBUTES`.

As linhas citadas são do `backend/sggd/settings.py` da `origin/deploy/aws`. É a versão que fica após o merge, porque a integração não altera esse arquivo.

**Única variável nova na convergência:**

| Variável | Valor | Onde é lida | Motivo |
|----------|-------|-------------|--------|
| `SGGD_PERFIL_SIMULADO` | `0` | `settings.py` L74 (padrão `"0"`) | Só tem efeito com `DEBUG` (`apps/acesso/autenticacao.py` L41-42, `modo_simulado_ativo`), e a classe está comentada em `REST_FRAMEWORK`. Defini-la explicitamente garante o perfil simulado desligado em produção, mesmo que alguém religue `DJANGO_DEBUG` ou descomente a classe. |

**Regra:** todo módulo novo que exigir variável atualiza o `backend/.env.example` **e esta lista** no mesmo PR.

**Contexto da borda: CloudFront → ALB em HTTP (listener HTTP:80, ALB sem HTTPS)**

- **Redirecionamento para HTTPS:** o `SECURE_SSL_REDIRECT` depende de `DJANGO_SECURE_SSL_REDIRECT` (`settings.py` L250-253, padrão `False`). Essa variável não está na task definition, então o redirecionamento está **desligado** e deve continuar assim. Se fosse ligado agora, haveria loop de redirect: o Django sempre veria a requisição como HTTP, com ou sem `DJANGO_TRUST_PROXY`, porque o `X-Forwarded-Proto` do ALB seria `http`.
- **HSTS:** o `SECURE_HSTS_SECONDS` vem de `DJANGO_HSTS_SECONDS` (L255-256, padrão `0`), também desligado. O HSTS pode ser aplicado no CloudFront, com uma response headers policy.
- **Cookies:** `SESSION_COOKIE_SECURE` e `CSRF_COOKIE_SECURE` (L232-233) seguem `not DEBUG`. Funcionam porque o navegador fala HTTPS com o CloudFront.
- **CSRF:** a checagem de `Origin` contra `DJANGO_CSRF_TRUSTED_ORIGINS` funciona mesmo com o salto em HTTP. A checagem de `Referer` só roda quando `is_secure()` é verdadeiro.

**Evoluções condicionadas (não adicionar agora)**

| Variável | Condição para ativar | Valor | Onde é lida | Risco se ativar antes |
|----------|----------------------|-------|-------------|------------------------|
| `DJANGO_TRUST_PROXY` | HTTPS no ALB (listener 443 com ACM e CloudFront → ALB em HTTPS). Alternativa: usar `CloudFront-Forwarded-Proto`, o que exige incluí-lo na origin request policy, mudar a L245 para `HTTP_CLOUDFRONT_FORWARDED_PROTO` (mudança de código) e restringir o security group do ALB ao prefix list do CloudFront. | `1` | `settings.py` L244-245 (`SECURE_PROXY_SSL_HEADER`) | Sem benefício hoje. Com o header do CloudFront e o ALB aberto, o header pode ser falsificado. |
| `DJANGO_SECURE_SSL_REDIRECT` | Depois da linha acima, com `SECURE_REDIRECT_EXEMPT = [r"^health/$"]`, para o health check do ALB não ser redirecionado | `1` | `settings.py` L250-253 | Loop de redirect e health check falhando |
| `DJANGO_HSTS_SECONDS` | HTTPS de ponta a ponta (ou aplicar no CloudFront) | ex.: `31536000` | `settings.py` L255-256 | Prende navegadores em HTTPS antes de a configuração estar estável |
| `POSTGRES_SSL_ROOT_CERT` | Endurecimento (P2). Hoje o RDS PostgreSQL 18 já força SSL e o libpq usa `sslmode=prefer`: a conexão é cifrada, mas o certificado do servidor não é verificado. Exige copiar o bundle de CA global do RDS para a imagem (ex.: `/app/certs/global-bundle.pem`) no mesmo PR. | caminho do bundle no container | `settings.py` L144-145 (`sslmode=verify-full`) | Sem o arquivo na imagem, a conexão com o banco falha |

**Variáveis condicionadas a decisões do grupo** (não definidas no código):
- parâmetros da integração com a folha (`SGGD_FOLHA_*`), conforme o formato escolhido: arquivo em bucket S3 ou API;
- prazos configuráveis, como o prazo de recurso, se não ficarem no banco.

### 4.6 Estratégia de merge

```mermaid
flowchart LR
  deployAws["origin/deploy/aws"] -->|"merge feito, urls.py resolvido"| conv["develop"]
  conv -->|"PR + pipeline verde"| deployAws2["deploy/aws"]
  deployAws2 -->|"PR"| mainBranch["main"]
  mainBranch -->|"passo final"| pipe["CodePipeline: origem passa a ser main"]
```

1. **Feito.** A base é `develop`.
2. **Feito.** Merge de `origin/deploy/aws` em `develop`, com o conflito de `backend/sggd/urls.py` resolvido.
3. Aplicar os ajustes mínimos da tarefa A2: `.gitignore` na raiz, remoção do `node_modules` da raiz e `.env.example`.
4. Abrir PR de `develop` para `deploy/aws`. A pipeline atual dispara em `deploy/aws` e faz o deploy no ECS.
5. Com a pipeline verde e o deploy validado, abrir PR de `deploy/aws` para `main`.
6. **Passo final (Maria Julia):** na CodePipeline, trocar o `BranchName` da ação **Source** de `deploy/aws` para `main` e ajustar o **filtro de branches do trigger** (`push > branches > includes`) para `main`. Validar com um commit vazio via PR. Proteger a `main`, exigindo PR, e passar a abrir as branches de feature a partir da `main`.

### 4.7 Checklist pós-merge

- [ ] `lint-imports` com todos os contratos mantidos (FF1)
- [ ] `python manage.py makemigrations --check --dry-run` sem mudanças
- [ ] `coverage run manage.py test` verde e `coverage report --fail-under=$COV_MIN` (FF4). Conferir no log que os testes de `test_login.py` rodaram e anotar a contagem real.
- [ ] bandit (FF2) e pip-audit (FF3) sem bloqueios
- [ ] `docker build` concluído e trivy sem CRITICAL (FF5); imagem publicada no ECR
- [ ] `npm ci`, `npm audit` (FF6) e `npm run build` verdes
- [ ] Deploy no ECS com `normativa/0001` e `auditoria/0003` aplicadas (log do container)
- [ ] `GET /health/` respondendo 200 no target group do ALB
- [ ] Pelo domínio do CloudFront: login, `GET /api/auth/me/` e um POST com CSRF, como criar um indicador em `/api/normativa/indicadores/`
- [ ] Traces de `/api/*`, incluindo `/api/normativa/*`, visíveis no Grafana (Tempo) da EC2 com otel-lgtm, com `service.name` correto
- [ ] Logs da aplicação chegando no Loki e correlacionados com o trace

---

## 5. Plano de ação priorizado

Legenda: **P0** bloqueia a entrega; **P1** importante; **P2** desejável. Esforço: **P** até meio dia, **M** de 1 a 2 dias, **G** 3 dias ou mais.

### Trilha A — Convergência e pipeline (maior peso na AV2)

| ID | Tarefa | Prio | Esforço | Depende de | Critério de aceite | Responsável |
|----|--------|------|---------|------------|--------------------|-------------|
| ~~A1~~ | ~~**Feita.** Merge de `origin/deploy/aws` em `develop`, com `urls.py` resolvido~~ | ~~P0~~ | ~~P~~ | ~~—~~ | ~~`develop` tem as rotas `api/normativa/`, `health/` e `observability-check/`~~ | ~~Maria Julia~~ |
| A2 | Remover `node_modules/` da raiz do índice (`git rm -r --cached node_modules`), criar `.gitignore` na raiz e atualizar `backend/.env.example` (com `SGGD_PERFIL_SIMULADO=0` e as variáveis do deploy) | P0 | P | A1 | `git ls-files node_modules` vazio; `.env.example` documenta todas as variáveis lidas no `settings.py` | Maria Julia |
| ~~A3~~ | ~~Renomear `backend/apps/acesso/testes_login.py` para `test_login.py`~~ | ~~P0~~ | ~~P~~ | ~~A1~~ | ~~O log da FF4 mostra os 6 testes de login rodando~~ | ~~Matheus~~ |
| A4 | Adicionar `SGGD_PERFIL_SIMULADO=0` na task definition `sggd-backend` e confirmar que `DJANGO_SECURE_SSL_REDIRECT` continua ausente ou `0` | P0 | P | — | Nova revisão da task definition ativa no serviço | Maria Julia |
| A5 | Pipeline verde em `develop` (FF1 a FF6) | P0 | M | A1-A3 | Todos os estágios do CodeBuild verdes; contagem real de testes registrada | Maria Julia (pipeline), Matheus (testes que falharem) |
| A6 | Merge em `deploy/aws`, deploy no ECS e checklist da seção 4.7 | P0 | M | A4, A5 | Todos os itens do checklist marcados, incluindo traces no Grafana | Maria Julia |
| A7 | Merge de `deploy/aws` em `main` e troca da origem da CodePipeline (`BranchName` e filtro do trigger) para `main`, mais proteção da `main` | P0 | P | A6 | Um push via PR na `main` dispara a pipeline; um push em `deploy/aws` não dispara | Maria Julia |
| A8 | Restringir a exceção do import-linter às duas conhecidas (ou refatorar os testes) e ligar `unmatched_ignore_imports_alerting = error` | P1 | P | A1 | `lint-imports` verde sem `apps.*.tests -> apps.**` | Matheus (refatoração dos testes), Maria Julia (`.importlinter`) |
| A9 | Middleware de `/health/` antes da validação de host e restrição de `DJANGO_ALLOWED_HOSTS` | P1 | P | A6 | Com `ALLOWED_HOSTS` restrito, o target group fica healthy e um host arbitrário recebe 400 | Maria Julia |
| A10 | Política de subida do `COV_MIN` (60% e depois 70%) documentada e aplicada no `buildspec-backend.yml` | P1 | P | A5 | `COV_MIN` atualizado a cada entrega de módulo | Maria Julia (buildspec), Matheus (testes) |
| A11 | Nova fitness function `makemigrations --check --dry-run` no `buildspec-backend.yml` | P1 | P | A5 | O build falha quando há model sem migration | Maria Julia |
| A12 | Pinar as versões do OTel no `requirements.txt` e a versão do instalador do trivy (hoje via script da branch `main` do GitHub) | P1 | P | A5 | Builds reprodutíveis; pip-audit verde | Maria Julia |
| A13 | Exportar a task definition (`aws ecs describe-task-definition`) e a configuração do otel-lgtm para o repositório (ex.: `infra/`), sem segredos | P1 | P | A6 | Arquivos versionados; segredos substituídos por referências ao Secrets Manager ou SSM | Maria Julia |

### Trilha B — Módulos de negócio

Ordem de dependência:

```mermaid
flowchart LR
  normativa["normativa"] --> ciclo["competencia e ciclo"]
  ciclo --> coleta["coleta"]
  coleta --> apuracao["apuracao: regras_para_apuracao"]
  apuracao --> recurso["recurso"]
  recurso --> publicacao["publicacao e consulta"]
  publicacao --> pagamento["pagamento"]
```

Regras para todos os módulos:
- Cada módulo expõe um `interface.py` e só consome outros módulos pela interface deles, respeitando o import-linter.
- Não há FK entre apps: as referências são por identificador.
- Toda operação sensível chama `auditoria.interface.registrar`.
- Os testes de cada camada ficam com o **Matheus**, e o resto com o **time de código**.
- As regras em aberto estão na seção 6. Nada deve ser implementado com base em suposição.

| ID | Módulo / camada | Tarefa | Prio | Esforço | Depende de | Critério de aceite |
|----|-----------------|--------|------|---------|------------|--------------------|
| B0.1 | normativa / API | Fechar as lacunas que o grupo confirmar: edição de regra, normativa e competência (hoje só GET e POST em `normativa/urls.py`) | P0 | M | Dúvidas N1 e N2 | Endpoints com testes e auditoria |
| B0.2 | normativa / front | Decidir o destino de `Indicadores.tsx`: ganhar rota via API ou ser removida | P0 | P | — | Sidebar sem link quebrado |
| ~~B0.3~~ | ~~normativa / interface~~ | ~~Congelar `indicadores_para_coleta` e `regras_para_apuracao` como contrato estável~~ | ~~P0~~ | ~~P~~ | ~~—~~ | ~~Testes de contrato em `normativa/tests.py`~~ |
| ~~B1.1~~ | ~~apuracao (ciclo) / model~~ | ~~Model do ciclo por competência (ano e mês, status, datas) e migration. O encerramento é da apuração (docstring de `normativa/models.py` L13-15). A competência é validada via `normativa.interface`.~~ | ~~P0~~ | ~~M~~ | ~~B0.3, dúvidas C1 e C2~~ | ~~`makemigrations --check` limpo~~ |
| ~~B1.2~~ | ~~apuracao (ciclo) / services~~ | ~~`abrir_ciclo` e `encerrar_ciclo` (permissão `encerrar_ciclo`) com validações~~ | ~~P0~~ | ~~M~~ | ~~B1.1~~ | ~~Testes de transição e de permissão~~ |
| ~~B1.3~~ | ~~apuracao (ciclo) / API~~ | ~~`GET /api/apuracao/ciclos/` (com progresso por status) e `POST /api/apuracao/ciclos/{ano}-{mes}/encerrar/`; incluir `api/apuracao/` em `sggd/urls.py`~~ | ~~P0~~ | ~~P~~ | ~~B1.2~~ | ~~Testes de API, 403 sem permissão~~ |
| ~~B1.4~~ | ~~apuracao (ciclo) / auditoria~~ | ~~Registrar a abertura e o encerramento~~ | ~~P0~~ | ~~P~~ | ~~B1.2~~ | ~~Registro visível em `/api/auditoria/`~~ |
| ~~B2.1~~ | ~~coleta / model~~ | ~~`RegistroIndicador` (competência, unidade, indicador, valor, status, responsável) e histórico~~ | ~~P0~~ | ~~M~~ | ~~B1.1, dúvidas L1-L4~~ | ~~Migration criada~~ |
| B2.2 | coleta / services | Gerar os registros a partir de `normativa.interface.indicadores_para_coleta`; máquina de estados (rascunho, envio, validação, correção, devolução); escopo via `cadastro.interface.escopo_do_request` | P0 | G | B2.1 | Testes de cada transição válida e inválida e de escopo |
| B2.3 | coleta / API | `GET/PATCH /api/coleta/registros/` e as ações `enviar`, `validar`, `solicitar-correcao` e `devolver` | P0 | M | B2.2 | Testes de API com permissão e escopo |
| B2.4 | coleta / front | Trocar o mock de Preenchimento, Validação e `IndicadorDetalhes` pela API (detalhes abaixo) | P0 | M | B2.3 | As telas funcionam sem `REGISTROS_INICIAIS` |
| ~~B2.5~~ | ~~coleta / auditoria~~ | ~~Registrar cada transição de status~~ | ~~P0~~ | ~~P~~ | ~~B2.2~~ | ~~Testes verificando o registro~~ |
| ~~B3.1~~ | ~~apuracao / model~~ | ~~Resultado por competência (por unidade ou por servidor, conforme a dúvida A1) e homologação~~ | ~~P0~~ | ~~M~~ | ~~B2.1, dúvidas A1-A5~~ | ~~Migration criada~~ |
| ~~B3.2~~ | ~~apuracao / services~~ | ~~`calcular_pontuacao(ano, mes)` aplicando `ORIENTACAO_CALCULO` (formas `proporcao`, `media_subindicadores` e `nota_informada`) com `regras_para_apuracao` e `soma_pesos_de_primeiro_nivel`; `homologar` (permissão `homologar_resultado`)~~ | ~~P0~~ | ~~G~~ | ~~B3.1, B2.2~~ | ~~Testes com casos da planilha atual do Google Sheets (fornecida pelo grupo)~~ |
| ~~B3.3~~ | ~~apuracao / API~~ | ~~`GET /api/apuracao/resultados/?ano&mes`, `GET /api/apuracao/resumo/?ano&mes` (com escopo) e `POST .../homologar/`~~ | ~~P0~~ | ~~M~~ | ~~B3.2~~ | ~~Testes de API~~ |
| B3.4 | apuracao / front | Dashboard e Fechamento via API; remover o cálculo do front (`AppContext.tsx` L549-550) | P0 | M | B3.3, B1.3 | Nenhum cálculo de pontos no front |
| ~~B3.5~~ | ~~apuracao / auditoria~~ | ~~Registrar o cálculo e a homologação~~ | ~~P0~~ | ~~P~~ | ~~B3.2~~ | ~~Testes~~ |
| B4.1 | recurso / model | `Recurso` (resultado contestado, motivo, status, decisão, julgador, datas) | P1 | M | B3.1, dúvidas R1-R4 | Migration criada |
| B4.2 | recurso / services | `apresentar_recurso` (Avaliado) e `julgar_recurso` (CAM/SECOGE). Um recurso deferido aciona novo cálculo via `apuracao.interface` | P1 | M | B4.1, B3.2 | Testes de prazo, permissão e recálculo |
| B4.3 | recurso / API | `GET/POST /api/recurso/recursos/` e `POST .../{id}/julgar/` | P1 | P | B4.2 | Testes de API |
| B4.4 | recurso / front | Telas novas "Meus recursos" e "Análise de recursos" (não há mock hoje) | P1 | M | B4.3 | Rotas protegidas por `apresentar_recurso` e `julgar_recurso` |
| B4.5 | recurso / auditoria | Registrar a apresentação e o julgamento | P1 | P | B4.2 | Testes |
| B5.1 | publicacao / model | Publicação por competência (data, responsável, situação) | P1 | P | B3.1, dúvidas P1 e P2 | Migration criada |
| B5.2 | publicacao / services | `publicar_resultado` (permissão `publicar_resultado`), respeitando os recursos pendentes conforme a regra decidida | P1 | M | B5.1, B4.2 | Testes |
| B5.3 | publicacao / API | `GET/POST /api/publicacao/publicacoes/`, `GET /api/publicacao/minha-pontuacao/?ano&mes` (permissão `consultar_propria_pontuacao`, só o `Avaliado` do usuário logado) e exportação CSV com escopo | P1 | M | B5.2 | Teste mostrando que um servidor não vê a pontuação de outro |
| B5.4 | publicacao / front | Tela nova "Minha pontuação" e botão de exportar no Dashboard e no Fechamento | P1 | M | B5.3 | Fluxo do perfil Avaliado completo |
| B5.5 | publicacao / auditoria | Registrar a publicação e as exportações | P1 | P | B5.2 | Testes |
| B6.1 | pagamento / model | `RemessaFolha` com itens e status | P1 | M | B5.1, dúvidas F1-F4 | Migration criada |
| B6.2 | pagamento / services | `gerar_remessa` a partir dos resultados publicados (permissão `enviar_resultado_folha`), no formato decidido | P1 | G | B6.1 | Teste do arquivo ou payload gerado contra o layout acordado |
| B6.3 | pagamento / API | `GET/POST /api/pagamento/remessas/` e download do arquivo | P1 | P | B6.2 | Testes de API |
| B6.4 | pagamento / front | Tela nova "Envio para a folha" | P1 | M | B6.3 | Rota protegida por `enviar_resultado_folha` |
| B6.5 | pagamento / auditoria e infra | Registrar a geração e o envio; listar as variáveis `SGGD_FOLHA_*` na seção 4.5 e no `.env.example` | P1 | P | B6.2 | Variáveis adicionadas manualmente na task definition |

**Telas que hoje usam mock: endpoint necessário e o que sai do `AppContext`**

| Tela | Endpoints necessários | O que sai de `frontend/src/context/AppContext.tsx` e `mockData.ts` |
|------|-----------------------|---------------------------------------------------------------------|
| **Preenchimento** | `GET /api/coleta/registros/?ano&mes`, `PATCH /api/coleta/registros/{id}/` (rascunho), `POST /api/coleta/registros/{id}/enviar/`; para `IndicadorDetalhes`, `GET /api/normativa/coleta/indicadores/` (**já existe**) | `registros`, `REGISTROS_INICIAIS`, `salvarRascunho`, `enviarParaRevisao`, `atualizarRegistro`, `addHistorico`, o `registrarAuditoria` local e `INDICADORES_CATALOGO` |
| **Validação** | `GET /api/coleta/registros/?ano&mes&status=Enviado`, `POST .../{id}/validar/`, `POST .../{id}/solicitar-correcao/` e `POST .../{id}/devolver/` | `validarRegistro`, `solicitarCorrecao`, `devolverRegistro` e o cálculo de `pontos` e `pontuacaoFinal` (L549-550) |
| **Fechamento** | `GET /api/apuracao/ciclos/` (com progresso) e `POST /api/apuracao/ciclos/{ano}-{mes}/encerrar/` | `competencias`, `COMPETENCIAS`, `COMPETENCIA_ATUAL_ID`, `setCompetencias`, `fecharCompetencia` e as `ETAPAS` fixas de `Fechamento.tsx` e `FluxoStatus.tsx` |
| **Dashboard** | `GET /api/apuracao/resumo/?ano&mes` (com escopo) e `GET /api/apuracao/ciclos/` (para o seletor) | A dependência de `registros` e `competencias` mock; `competenciaId` e `definirCompetencia` passam a ser alimentados pela API |
| (limpeza final) | — | Exports sem uso de `mockData.ts`, `AUDITORIA_INICIAL`, `setAuditoria` e o ramo `fonteCadastro === 'mock'` |

### Trilha C — Front, qualidade e observabilidade (P1)

| ID | Tarefa | Prio | Esforço | Depende de | Critério de aceite | Responsável |
|----|--------|------|---------|------------|--------------------|-------------|
| C1 | Interceptor de 401 em `api.ts` que limpa a sessão e volta para o login; mensagens distintas para 403 e 429 | P1 | P | — | Uma sessão expirada leva ao login | Time de código |
| C2 | Mapeamento de perfis no front: Técnico e a distinção entre gestor e coordenador (usar `Avaliado.perfil` via `/api/auth/me/`) | P1 | M | Dúvida L1 | Sidebar correta para cada um dos 4 grupos | Time de código |
| C3 | Alinhar a permissão de `/usuarios-permissoes` (`permissoes.ts`) com a Sidebar | P1 | P | — | Rota e menu consistentes | Time de código |
| C4 | Vitest e Testing Library no front, com testes de `api.ts`, `permissoes.ts` e `RotaProtegida` | P1 | M | — | `npm test` verde localmente | Matheus |
| C5 | Adicionar `npm run lint` e `npm test` no `buildspec-frontend.yml` | P1 | P | C4 | O build do front falha em erro de lint ou teste | Maria Julia (buildspec), Matheus (testes) |
| C6 | Health check de prontidão que testa o banco (`/health/ready/`, separado do liveness) | P1 | P | A9 | Retorna 503 com o banco fora | Maria Julia |
| C7 | Dashboard do Grafana versionado (latência, erros e taxa por rota `/api/*`) e spans manuais nos services de coleta, apuração e pagamento | P1 | M | A6, B2.2 | Painel importável a partir do repositório; spans `calcular_pontuacao` e `gerar_remessa` visíveis no Tempo | Maria Julia |

### Trilha E — Endurecimento da borda e do banco (P2, Maria Julia)

| ID | Tarefa | Prio | Esforço | Depende de | Critério de aceite |
|----|--------|------|---------|------------|--------------------|
| E1 | HTTPS no ALB (443 com ACM) ou uso de `CloudFront-Forwarded-Proto` com o security group do ALB restrito ao prefix list do CloudFront; depois, `DJANGO_TRUST_PROXY=1` | P2 | M | A6 | `request.is_secure()` verdadeiro atrás do CloudFront |
| E2 | `DJANGO_SECURE_SSL_REDIRECT=1` com `SECURE_REDIRECT_EXEMPT` para `^health/$` e `DJANGO_HSTS_SECONDS` (ou HSTS no CloudFront) | P2 | P | E1 | Sem loop; health check healthy |
| E3 | `POSTGRES_SSL_ROOT_CERT` com `verify-full` e o bundle de CA do RDS copiado na imagem | P2 | P | A6 | Conexão verificada; a task sobe normalmente |

### Trilha D — Limpeza (P2, time de código)

| ID | Tarefa | Prio | Esforço | Critério de aceite |
|----|--------|------|---------|--------------------|
| D1 | Remover o código morto listado na seção 3.3 | P2 | P | `npm run lint` e `lint-imports` verdes; nenhum asset sem uso |
| D2 | Trocar os FKs por string de `auditoria` para `cadastro.Unidade` e `Distrito` por identificadores com snapshot textual | P2 | M | Migration com preservação de dados; testes de auditoria verdes |

---

## 6. Dúvidas em aberto (regras de negócio que o código não responde)

**Normativa**
- ~~**N1.** O que falta exatamente para a normativa ser considerada pronta?~~
- ~~**N2.** Uma regra de cálculo pode ser editada depois de vinculada a uma competência? Hoje a normativa vinculada é bloqueada em `normativa/models.py` (`Normativa.clean`).~~

**Coleta e validação**
- ~~**L1.** Quem lança os resultados? O RBAC dá `registrar_resultado` ao grupo Técnico, mas o front mostra Preenchimento para o gestor.~~
- ~~**L2.** Quem valida e quem homologa? `homologar_resultado` é só do CAM/SECOGE, mas o front mostra Validação para o coordenador e para o seab. A validação pelo coordenador é uma etapa separada da homologação?~~
- ~~**L3.** Qual a diferença entre "solicitar correção" (status Em revisão) e "devolver" (status Devolvido)?~~
- ~~**L4.** Pode haver reenvio ou alteração depois da validação?~~

**Cálculo**
- ~~**A1.** Qual a granularidade do registro: por unidade e indicador, ou por servidor? Como a nota da unidade vira a gratificação de cada servidor?~~
- ~~**A2.** De onde vem o cargo do servidor? `Avaliado` não tem esse campo, mas a `RegraCalculo` filtra por cargo.~~
- ~~**A3.** A pontuação vira valor em reais? Se sim, qual o valor-base, o teto e a proporcionalidade (afastamentos, dias trabalhados)?~~
- ~~**A4.** Qual a regra de arredondamento? O protótipo usa 1 casa decimal.~~
- ~~**A5.** Como tratar indicador sem meta? A `ORIENTACAO_CALCULO` diz que a apuração não calcula: isso zera a nota ou exclui o indicador da soma?~~

**Ciclo**
- ~~**C1.** Existe prazo de fechamento? Hoje aparece só como `dataPrevistaFechamento` no mock.~~
- ~~**C2.** O que acontece com registros não enviados no encerramento? Um ciclo pode ser reaberto?~~

**Recurso**
- ~~**R1.** Qual o prazo para apresentar recurso? Ele conta a partir da homologação ou da publicação?~~
- ~~**R2.** Quantas instâncias de julgamento existem?~~
- ~~**R3.** O recurso suspende a publicação ou o envio para a folha?~~
- ~~**R4.** Um recurso deferido recalcula só o servidor ou a unidade inteira?~~

**Publicação**
- ~~**P1.** A publicação é um passo separado do encerramento? Ela é individual ou em lista?~~
- ~~**P2.** O que o servidor vê na consulta: só a nota final ou o detalhamento por indicador?~~

**Pagamento**
- ~~**F1.** Qual o formato da integração com a folha: arquivo (CSV, TXT de layout fixo) ou API?~~
- ~~**F2.** Qual o sistema de folha de destino e quais campos vão na remessa?~~
- ~~**F3.** Como a folha confirma o recebimento?~~
- ~~**F4.** Como tratar correções depois do envio?~~

**Relatórios**
- ~~**REL1.** Quais relatórios entram, em que formato (CSV, XLSX ou PDF) e para quais perfis?~~

**Autenticação**
- ~~**AU1.** Quando entra a autenticação institucional (OIDC ou SAML)? Hoje há só sessão Django, marcada como provisória em `settings.py` L136.~~
