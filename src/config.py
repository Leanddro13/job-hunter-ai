import logging
import os
import re
from pathlib import Path
from typing import Iterable, Optional

from dotenv import load_dotenv

# Define diretórios base do projeto
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
WORKFLOWS_DIR = BASE_DIR / ".github" / "workflows"

# Caminhos de arquivos de dados
CURRICULO_PATH = DATA_DIR / "curriculo.md"
SEEN_JOBS_PATH = DATA_DIR / "seen_jobs.json"

# Carrega variáveis do arquivo .env se existir (modo local)
load_dotenv(dotenv_path=BASE_DIR / ".env")

# Configurações de API e Credenciais
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
GOOGLE_SEARCH_API_KEY = os.getenv("GOOGLE_SEARCH_API_KEY", "")
GOOGLE_CSE_ID = os.getenv("GOOGLE_CSE_ID", "")

SENSITIVE_ENV_KEYS = (
    "GEMINI_API_KEY",
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
    "GOOGLE_SEARCH_API_KEY",
    "GOOGLE_CSE_ID",
)

# Padrões Regex para mascarar credenciais mesmo em URLs de exceções HTTP (defesa em profundidade)
SECRET_REGEX_PATTERNS = [
    (re.compile(r"bot\d{5,15}:[A-Za-z0-9_-]{15,}"), "bot[REDACTED_TOKEN]"),
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"([?&](?:api_?key|key|token|access_token)=)[^&\s\"']+"), r"\1[REDACTED]"),
]


def sanitize_log_message(message: str, extra_secrets: Optional[Iterable[str]] = None) -> str:
    """
    Remove valores de variáveis de ambiente sensíveis e padrões de tokens/API keys
    de strings de log para evitar vazamento de credenciais no console ou GitHub Actions.
    """
    if not message:
        return message

    sanitized = str(message)

    # 1. Mascara padrões conhecidos via Regex (URLs do Telegram Bot, Google API Keys, query params)
    for pattern, replacement in SECRET_REGEX_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)

    # 2. Mascara valores exatos carregados nas variáveis de ambiente sensíveis
    secret_values: list[str] = []
    for env_key in SENSITIVE_ENV_KEYS:
        val = os.getenv(env_key, "").strip()
        if len(val) >= 4:
            secret_values.append(val)

    for static_val in (
        GEMINI_API_KEY,
        TELEGRAM_BOT_TOKEN,
        TELEGRAM_CHAT_ID,
        GOOGLE_SEARCH_API_KEY,
        GOOGLE_CSE_ID,
    ):
        if static_val and len(static_val.strip()) >= 4:
            secret_values.append(static_val.strip())

    if extra_secrets:
        for item in extra_secrets:
            if item and len(str(item).strip()) >= 4:
                secret_values.append(str(item).strip())

    # Ordena do maior para o menor para evitar substituições parciais
    for secret in sorted(set(secret_values), key=len, reverse=True):
        sanitized = sanitized.replace(secret, "[REDACTED]")

    return sanitized


class SecretSanitizingFilter(logging.Filter):
    """
    Filtro centralizado do módulo logging que intercepta e mascara qualquer segredo
    presente em mensagens de log ou tracebacks antes de chegarem ao stdout/CI.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            record.msg = sanitize_log_message(rendered)
            record.args = ()
            if record.exc_text:
                record.exc_text = sanitize_log_message(record.exc_text)
        except Exception:
            record.msg = sanitize_log_message(str(record.msg))
            record.args = ()
        return True


def configure_secure_logging(level: int = logging.INFO) -> None:
    """
    Configura o logging global da aplicação anexando o filtro de sanitização de segredos
    em todos os handlers ativos.
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    sanitizer = SecretSanitizingFilter()
    root_logger = logging.getLogger()
    if not any(isinstance(f, SecretSanitizingFilter) for f in root_logger.filters):
        root_logger.addFilter(sanitizer)
    for handler in root_logger.handlers:
        if not any(isinstance(f, SecretSanitizingFilter) for f in handler.filters):
            handler.addFilter(sanitizer)

    # Reduz verbosidade excessiva de bibliotecas HTTP/scraping de terceiros no console
    for noisy_logger in ("primp", "httpx", "httpcore", "ddgs", "google_genai"):
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)


def validate_config(required_keys: list[str] | None = None) -> dict[str, bool]:
    """
    Verifica se as variáveis de ambiente necessárias estão configuradas.
    Retorna um dicionário booleano (sem expor os valores das chaves).
    """
    keys_to_check = required_keys or [
        "GEMINI_API_KEY",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
    ]
    status = {}
    for key in keys_to_check:
        value = os.getenv(key)
        status[key] = bool(value and value.strip())
    return status
