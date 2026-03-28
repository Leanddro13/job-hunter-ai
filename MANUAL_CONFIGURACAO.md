# 📖 Manual Passo a Passo: Configuração, Segurança e Execução do Job Hunter AI

Este guia detalhado ensina, do absoluto zero, como obter todas as credenciais necessárias (100% gratuitas), configurar suas regras geográficas e de modalidade no currículo, rodar a suíte de testes com **PyTest** localmente e ativar a automação *serverless* segura pelo **GitHub Actions**.

---

## 📑 Índice
1. [Visão Geral das Credenciais](#1-visão-geral-das-credenciais)
2. [Passo 1: Obter a Chave da API do Google Gemini](#passo-1-obter-a-chave-da-api-do-google-gemini-gratuita)
3. [Passo 2: Criar o Bot no Telegram (Token)](#passo-2-criar-o-bot-no-telegram-token)
4. [Passo 3: Obter o seu Chat ID do Telegram](#passo-3-obter-o-seu-chat-id-do-telegram)
5. [Passo 4: (Opcional) Google Custom Search API](#passo-4-opcional-google-custom-search-api)
6. [Passo 5: Configuração, Currículo e Validação Local (PyTest)](#passo-5-configuração-currículo-e-validação-local-pytest)
7. [Passo 6: Ativar a Automação Segura no GitHub Actions](#passo-6-ativar-a-automação-segura-no-github-actions)
8. [Arquitetura de Segurança, Validação e Cache](#7-arquitetura-de-segurança-validação-e-cache)
9. [Perguntas Frequentes e Resolução de Problemas](#perguntas-frequentes-e-resolução-de-problemas)

---

## 1. Visão Geral das Credenciais

| Variável | Obrigatoriedade | Custo | Onde Conseguir |
| :--- | :---: | :---: | :--- |
| `GEMINI_API_KEY` | **Obrigatória** | Grátis | Google AI Studio |
| `TELEGRAM_BOT_TOKEN` | **Obrigatória** | Grátis | Telegram (`@BotFather`) |
| `TELEGRAM_CHAT_ID` | **Obrigatória** | Grátis | Telegram (`@userinfobot`) |
| `GOOGLE_SEARCH_API_KEY` | *Opcional* | Grátis (100 buscas/dia) | Google Cloud Console |
| `GOOGLE_CSE_ID` | *Opcional* | Grátis | Programmable Search Engine |

> [!NOTE]
> As chaves da Google Search API são **opcionais**: o sistema já possui o motor gratuito DuckDuckGo Deep Search embutido, que opera automaticamente como *fallback* sem necessidade de chaves pagas.

---

## Passo 1: Obter a Chave da API do Google Gemini (Gratuita)

A API do Gemini é usada para realizar a análise semântica das vagas contra o seu currículo, avaliando nível técnico real, modalidade e compatibilidade (Match %).

1. Acesse o **Google AI Studio**: [https://aistudio.google.com/](https://aistudio.google.com/)
2. Faça login com a sua conta Google.
3. No menu lateral ou no canto superior esquerdo, clique em **"Get API key"** (ou acesse [https://aistudio.google.com/app/apikey](https://aistudio.google.com/app/apikey)).
4. Clique em **"Create API key"**.
5. Selecione um projeto do Google Cloud existente ou crie um novo projeto automaticamente.
6. Uma chave alfanumérica será gerada (começando com `AIzaSy...`).
7. Clique em **Copy** e guarde-a temporariamente. Esta é a sua `GEMINI_API_KEY`.

---

## Passo 2: Criar o Bot no Telegram (Token)

O bot é o responsável por enviar os alertas em tempo real para o seu celular ou desktop.

1. Abra o **Telegram** no celular ou computador.
2. Na barra de pesquisa, busque por **`@BotFather`** (verifique o selo azul oficial).
3. Abra a conversa com o `@BotFather` e clique em **Iniciar** (ou envie `/start`).
4. Envie o comando:
   ```text
   /newbot
   ```
5. Escolha um **nome de exibição** para o bot. Exemplo:
   ```text
   Job Hunter Alertas
   ```
6. Escolha um **username** único terminado obrigatoriamente em `bot`. Exemplo:
   ```text
   meu_job_hunter_alerta_bot
   ```
7. O BotFather responderá com o seu **Token HTTP**:
   ```text
   Use this token to access the HTTP API:
   7123456789:AAFlkjw9e8u23n4kj234_kj234908usdf
   ```
8. Copie esse valor. Este é o seu `TELEGRAM_BOT_TOKEN`.

---

## Passo 3: Obter o seu Chat ID do Telegram

O Chat ID é o identificador numérico para onde o bot entregará as vagas aprovadas.

### ⚠️ Etapa Fundamental (Não pule esta etapa!):
Abra a conversa com o **seu bot recém-criado** no Telegram (pelo link enviado pelo BotFather, ex.: `t.me/meu_job_hunter_alerta_bot`) e clique em **INICIAR** (`/start`).  
*Sem essa primeira interação, a API do Telegram bloqueia o envio de mensagens pelo bot.*

### Como descobrir seu ID:
1. No Telegram, pesquise por **`@userinfobot`**.
2. Clique em **Iniciar** (`/start`).
3. O bot responderá com seus dados:
   ```text
   Id: 123456789
   First: SeuNome
   Lang: pt-br
   ```
4. O número exibido em **`Id:`** é o seu `TELEGRAM_CHAT_ID`.

---

## Passo 4: (Opcional) Google Custom Search API

Caso deseje complementar o motor gratuito do DuckDuckGo com a API oficial de busca do Google:

1. No **Google Cloud Console** ([console.cloud.google.com](https://console.cloud.google.com/)), ative a **Custom Search API**.
2. Em **Credenciais**, gere uma chave de API (`GOOGLE_SEARCH_API_KEY`).
3. No **Programmable Search Engine** ([programmablesearchengine.google.com](https://programmablesearchengine.google.com/)), crie um mecanismo configurado para buscar em "Toda a Web".
4. Copie o **Search engine ID** (`cx`) — este será o seu `GOOGLE_CSE_ID`.

---

## Passo 5: Configuração, Currículo e Validação Local (PyTest)

### 1. Instalar as Dependências
Na pasta raiz do projeto (`/home/leandro/Documentos/job-hunter-IA`), ative ou crie o ambiente virtual e instale os pacotes (incluindo `pydantic` v2 e `pytest`):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Criar o arquivo `.env`
Na raiz do projeto, copie o template `.env.example` para `.env` e preencha suas credenciais (este arquivo já está protegido no [.gitignore](file:///home/leandro/Documentos/job-hunter-IA/.gitignore) e nunca sobe para o Git):

```env
# Google Gemini API (Obrigatório)
GEMINI_API_KEY=AIzaSySuaChaveDoGeminiAqui

# Telegram Bot (Obrigatório)
TELEGRAM_BOT_TOKEN=7123456789:AAFlkjw9e8u23n4kj234_kj234908usdf
TELEGRAM_CHAT_ID=123456789

# Google Custom Search API (Opcional)
GOOGLE_SEARCH_API_KEY=
GOOGLE_CSE_ID=
```

### 3. Configurar Currículo, Localização e Regras de Modalidade
Abra [data/curriculo.md](file:///home/leandro/Documentos/job-hunter-IA/data/curriculo.md) e preencha suas habilidades, projetos e, **principalmente**, os campos de localização e modelo de trabalho:

* **Filtro Geográfico ("Falso Remoto"):** O validador **Pydantic v2 + Regex** em [src/models.py](file:///home/leandro/Documentos/job-hunter-IA/src/models.py) detecta automaticamente restrições ocultas em vagas remotas (ex.: *"Remoto apenas para residentes em SP"*, *"Exclusivo moradores de Curitiba/PR"*, *"Remote - US Only"*). Informe sua cidade/UF real para que o analisador aprove vagas do seu estado e bloqueie vagas restritas a outros estados/países:
  ```markdown
  * **Localização / Fuso:** São Paulo - SP, Brasil (BRT / UTC-3)
  ```
* **Filtro de Modalidade:** Se desejar bloquear automaticamente qualquer vaga `Híbrida` ou `Presencial`, defina:
  ```markdown
  * **Modelo de Trabalho Preferido:** Apenas Remoto
  ```
  *(Ou mantenha `Remoto, Híbrido ou Presencial` caso aceite atuar presencialmente na sua UF).*

### 4. Executar a Suíte de Testes Unitários (PyTest)
Valide toda a estrutura de extração, casos de borda geográficos, cache `set` em memória e sanitização de logs rodando:

```bash
.venv/bin/python -m pytest -v
```
*(Por padrão, o [pytest.ini](file:///home/leandro/Documentos/job-hunter-IA/pytest.ini) executa os 44 testes unitários 100% offline. Se quiser testar também as chamadas HTTP reais aos sites de vagas, rode `.venv/bin/python -m pytest -m live -v`).*

### 5. Verificar Variáveis e Testar o Telegram
Verifique o carregamento seguro das chaves (sem exibir os valores na tela):
```bash
.venv/bin/python src/main.py --check-config
```
Saída esperada:
```text
📋 Status das Variáveis de Ambiente:
 - GEMINI_API_KEY: ✅ Configurado
 - TELEGRAM_BOT_TOKEN: ✅ Configurado
 - TELEGRAM_CHAT_ID: ✅ Configurado
```

Envie uma mensagem real de teste ao seu Telegram:
```bash
.venv/bin/python src/main.py --test-telegram
```

### 6. Executar em Modo Simulado (Dry-Run)
Para rodar todo o pipeline sem salvar alterações em [data/seen_jobs.json](file:///home/leandro/Documentos/job-hunter-IA/data/seen_jobs.json) e sem disparar alertas reais:
```bash
.venv/bin/python src/main.py --dry-run
```

---

## Passo 6: Ativar a Automação Segura no GitHub Actions

O workflow [.github/workflows/job_hunter.yml](file:///home/leandro/Documentos/job-hunter-IA/.github/workflows/job_hunter.yml) executa o sistema de forma autônoma às **08h00** e **18h00 BRT** (`0 11 * * *` e `0 21 * * *` UTC).

### 1. Subir o Projeto para o GitHub
```bash
git remote add origin https://github.com/<seu-usuario>/<nome-do-repositorio>.git
git push -u origin main
```

### 2. Cadastrar os GitHub Secrets
1. No seu repositório no GitHub, acesse **Settings** > **Secrets and variables** > **Actions**.
2. Clique em **New repository secret** e cadastre:
   * `GEMINI_API_KEY`
   * `TELEGRAM_BOT_TOKEN`
   * `TELEGRAM_CHAT_ID`
   * *(Opcional)* `GOOGLE_SEARCH_API_KEY` e `GOOGLE_CSE_ID`

### 3. Verificar Permissões do GitHub Actions
O workflow já aplica o **Princípio do Menor Privilégio** diretamente no YAML:
* `permissions: {}` no topo do arquivo revoga qualquer permissão padrão do `GITHUB_TOKEN`.
* O job `unit-tests` roda com `contents: read` e **sem acesso aos Secrets**.
* Apenas o job `job-hunter` recebe `contents: write`, exclusivamente para versionar o cache [data/seen_jobs.json](file:///home/leandro/Documentos/job-hunter-IA/data/seen_jobs.json).

Para garantir que o repositório permita permissões declaradas no YAML:
1. Vá em **Settings** > **Actions** > **General**.
2. Confirme que o Actions está habilitado (e, caso sua conta exija liberação manual de escrita, marque **"Read and write permissions"** em *Workflow permissions* e salve).

### 4. Testar Manualmente na Nuvem
1. Abra a aba **Actions** no GitHub.
2. Selecione **Job Hunter AI - Automação Diária**.
3. Clique em **Run workflow** (você pode inclusive marcar as opções `dry_run` ou `mock_ai` no formulário manual para testar sem gastar cota).

---

## 7. Arquitetura de Segurança, Validação e Cache

Caso precise auditar ou demonstrar tecnicamente o funcionamento interno do projeto:

* **Validação Estrita (Pydantic v2 + Regex):** Definida em [src/models.py](file:///home/leandro/Documentos/job-hunter-IA/src/models.py), limpa HTML residual da raspagem, rejeita URLs malformadas (`javascript:`, links vazios), extrai JSON sujo do LLM (`parse_dirty_llm_json`) e identifica restrições geográficas via expressões regulares.
* **Trava Determinística + IA:** Em [src/services/ai_analyzer.py](file:///home/leandro/Documentos/job-hunter-IA/src/services/ai_analyzer.py), além do `SYSTEM_PROMPT` instruir o Gemini a penalizar vagas seniores disfarçadas e restrições regionais incompatíveis, `check_eligibility_constraints()` garante deterministicamente que nenhuma vaga fora da modalidade ou estado/país do candidato seja aprovada.
* **Cache Anti-Duplicidade em $O(1)$:** Em [src/services/storage.py](file:///home/leandro/Documentos/job-hunter-IA/src/services/storage.py), os hashes SHA-256 das URLs limpas (sem `utm_*`, `fbclid`, etc.) persistidos em [data/seen_jobs.json](file:///home/leandro/Documentos/job-hunter-IA/data/seen_jobs.json) são carregados em um `set` em memória (`_seen_set`), evitando reprocessamento e mantendo limite FIFO de 2.000 registros.
* **Sanitização de Logs no CI:** Em [src/config.py](file:///home/leandro/Documentos/job-hunter-IA/src/config.py), o filtro `SecretSanitizingFilter` intercepta todos os registros do `logging` e mascara tanto os valores das variáveis sensíveis quanto padrões de URL (`bot<TOKEN>`, `?key=<API_KEY>`) com `[REDACTED]`.

---

## Perguntas Frequentes e Resolução de Problemas

### ❌ Erro: "Telegram retornou 403 Forbidden: bot was blocked by the user"
* **Causa:** Você ainda não iniciou conversa com o bot recém-criado no Telegram.
* **Solução:** Abra o link do seu bot no Telegram e envie `/start`.

### ❌ Erro: "GEMINI_API_KEY não encontrada"
* **Causa:** O arquivo `.env` não está na raiz do projeto ou o nome da chave está incorreto.
* **Solução:** Execute `.venv/bin/python src/main.py --check-config` para verificar quais variáveis foram detectadas.

### 🌎 Por que uma vaga intitulada "Remota" foi reprovada por restrição geográfica?
* **Causa:** Muitas vagas anunciadas como remotas trazem exigências no corpo do texto como *"apenas para residentes em SP"* ou *"Remote (US Only)"*. Se o campo `Localização` em [data/curriculo.md](file:///home/leandro/Documentos/job-hunter-IA/data/curriculo.md) não confirmar residência na UF/país exigido, o sistema reprova automaticamente para evitar alertas inúteis.

### 🔒 Minhas chaves correm risco de aparecer nos logs públicos do GitHub Actions?
* **Não.** Além do mascaramento nativo dos **GitHub Secrets**, a aplicação possui o `SecretSanitizingFilter` em Python que higieniza mensagens de erro e tracebacks HTTP antes de imprimir qualquer linha no console, e inputs manuais do workflow são passados via variáveis de ambiente para evitar *script injection*.

### 🔄 Como limpar o histórico para reavaliar vagas já vistas?
* Basta esvaziar a lista no arquivo [data/seen_jobs.json](file:///home/leandro/Documentos/job-hunter-IA/data/seen_jobs.json) deixando apenas `[]`.

### 💰 O projeto pode gerar alguma cobrança no meu cartão?
* **Não!** O projeto utiliza exclusivamente o **Free Tier do Google Gemini** (com controle interno de *rate limit* de 15 RPM), o **GitHub Actions** (gratuito para repositórios públicos e 2.000 min/mês gratuitos para privados) e a **API gratuita do Telegram**.
