# 🤖 Job Hunter AI - Sistema Autônomo de Busca de Vagas

Sistema 100% autônomo, *serverless* e de custo zero executado via **GitHub Actions**. O robô realiza *web scraping* e *deep searching* 2 vezes ao dia (08h00 e 18h00 BRT) em busca de vagas e oportunidades nos ecossistemas de **Cibersegurança** e **Blockchain / Web3** (Estágio, Júnior, Freelance/Bounties e Bolsas de Pesquisa), valida e higieniza os dados com **Pydantic v2 + Regex**, analisa a aderência semântica e geográfica com o seu currículo utilizando o **Google Gemini** e dispara alertas formatados no **Telegram** apenas para vagas inéditas com *match* $\ge 60\%$.

---

## ✨ Principais Diferenciais Técnicos

* **Validação Estrita (Pydantic v2 + Regex):** Higieniza HTML/textos sujos da raspagem, extrai JSON mesmo de respostas sujas do LLM e detecta cláusulas ocultas de restrição geográfica (*"falso remoto"*, ex.: *"Remoto apenas para residentes em SP"* ou *"Remote - US Only"*).
* **Filtro Semântico e Regras de Negócio com Google Gemini:** Cruza descrição da vaga vs. currículo avaliando nível real (penalizando vagas sênior/pleno disfarçadas de júnior), modalidade (`Remoto`, `Híbrido`, `Presencial`) e elegibilidade geográfica.
* **Cache Anti-Duplicidade $O(1)$:** Carrega o histórico versionado em `data/seen_jobs.json` para um `set` em memória (`_seen_set`) garantindo verificação instantânea sem reprocessar vagas nem desperdiçar cota da API, com rotação FIFO (2.000 registros).
* **Segurança de CI/CD & Menor Privilégio:**
  * Credenciais isoladas exclusivamente em **GitHub Secrets**.
  * Workflow com `permissions: {}` global, job de testes isolado em modo somente-leitura (`contents: read`) sem acesso a secrets e `contents: write` restrito apenas ao job que versiona `data/seen_jobs.json`.
  * Filtro centralizado de logging (`SecretSanitizingFilter`) que mascara tokens e chaves de API antes de qualquer saída no console/CI.
* **Qualidade com PyTest:** Suíte de testes unitários cobrindo casos de borda de extração geográfica, validação Pydantic, cache em `set` e sanitização de logs.

---

## 🛠️ Arquitetura e Módulos

```
job-hunter-IA/
├── .github/workflows/
│   └── job_hunter.yml                     # CI/CD: PyTest + Cron (08h e 18h BRT) com menor privilégio
├── data/
│   ├── curriculo.md                       # Template com suas habilidades, localização e preferências
│   └── seen_jobs.json                     # Cache FIFO versionado anti-duplicidade
├── src/
│   ├── config.py                          # Variáveis de ambiente e SecretSanitizingFilter de logs
│   ├── models.py                          # Schemas Pydantic v2 + Regex (JobOpportunity e MatchAnalysis)
│   ├── main.py                            # Pipeline orquestrador central
│   ├── scrapers/
│   │   ├── web3_scraper.py                # Coletor Web3.career, Superteam Earn, CryptoJobsList
│   │   ├── cyber_scraper.py               # Coletor Remotive, Arbeitnow e GitHub Issues (BR)
│   │   └── deep_search.py                 # Motor de Deep Search / Dorks (Bolsas, Gupy, LinkedIn)
│   └── services/
│       ├── storage.py                     # Cache O(1) via set em memória + persistência JSON e SHA-256
│       ├── ai_analyzer.py                 # Cérebro Gemini + travas determinísticas de modalidade/região
│       └── notifier.py                    # Disparador de mensagens HTML da API do Telegram
├── tests/                                 # Suítes PyTest (casos de borda, segurança, storage, IA e scrapers)
├── pytest.ini                             # Configuração do PyTest (separa testes unitários de live HTTP)
├── requirements.txt                       # Dependências do projeto
├── .env.example                           # Template de variáveis de ambiente
└── .gitignore                             # Arquivos protegidos e ignorados pelo Git
```

---

## 🚀 Como Executar Localmente

### 1. Clonar e Instalar Dependências
```bash
git clone <url-do-repositorio>
cd job-hunter-IA
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configurar Variáveis de Ambiente
Copie o arquivo de exemplo e preencha suas chaves:
```bash
cp .env.example .env
```
Variáveis suportadas:
* `GEMINI_API_KEY`: Chave da API do Google Gemini ([Google AI Studio](https://aistudio.google.com/)).
* `TELEGRAM_BOT_TOKEN`: Token gerado pelo `@BotFather`.
* `TELEGRAM_CHAT_ID`: ID do seu chat ou canal com o bot (obtido pelo `@userinfobot`).
* `GOOGLE_SEARCH_API_KEY` *(Opcional)*: Chave da Google Custom Search API.
* `GOOGLE_CSE_ID` *(Opcional)*: ID do seu mecanismo de busca customizado.

### 3. Personalizar o Currículo
Edite o arquivo `data/curriculo.md` incluindo suas informações reais (incluindo cidade/UF em **Localização** e sua preferência de **Modelo de Trabalho**), links de projetos e áreas de interesse.

### 4. Validar e Rodar
```bash
# Verifica se as chaves foram carregadas (sem expor valores no terminal)
python src/main.py --check-config

# Testa o envio de mensagem para o seu Telegram
python src/main.py --test-telegram

# Executa em modo de inspeção (sem salvar histórico e sem mandar alertas reais)
python src/main.py --dry-run

# Executa o pipeline completo oficial
python src/main.py
```

---

## 🧪 Executando os Testes (PyTest)

Para rodar toda a suíte de testes unitários e casos de borda (100% offline e determinístico):
```bash
pytest -v
```

Para executar também os testes de integração real com as APIs externas de vagas:
```bash
pytest -m live -v
```

---

## ☁️ Automação no GitHub Actions

O workflow [job_hunter.yml](file:///.github/workflows/job_hunter.yml) executa os testes unitários via **PyTest** e roda os coletores automaticamente:
* **08h00 BRT** (`0 11 * * *` UTC)
* **18h00 BRT** (`0 21 * * *` UTC)
* **Manual** via botão `Run workflow` na aba **Actions**.

### Como configurar os Secrets no GitHub:
1. Acesse seu repositório no GitHub: **Settings > Secrets and variables > Actions > New repository secret**.
2. Adicione as chaves:
   * `GEMINI_API_KEY`
   * `TELEGRAM_BOT_TOKEN`
   * `TELEGRAM_CHAT_ID`
   * `GOOGLE_SEARCH_API_KEY` *(Opcional)*
   * `GOOGLE_CSE_ID` *(Opcional)*
