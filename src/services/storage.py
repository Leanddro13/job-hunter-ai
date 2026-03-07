import hashlib
import json
import logging
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from src.config import SEEN_JOBS_PATH

logger = logging.getLogger(__name__)

TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
    "fbclid",
    "gclid",
    "si",
}


def clean_url(url: str) -> str:
    """
    Remove parâmetros comuns de tracking e fragmentos da URL para evitar duplicatas por variações de link.
    """
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        if not parsed.netloc and not parsed.path:
            return url.strip()

        # Filtra os parâmetros de tracking
        filtered_query = [
            (k, v) for k, v in parse_qsl(parsed.query)
            if k.lower() not in TRACKING_QUERY_PARAMS
        ]

        cleaned = urlunparse((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            parsed.params,
            urlencode(filtered_query),
            "",  # Remove hash/fragmento (#)
        ))
        return cleaned
    except Exception as e:
        logger.warning(f"Erro ao limpar URL '{url}': {e}")
        return url.strip()


def generate_job_id(url: str = "", title: str = "", company: str = "") -> str:
    """
    Gera um identificador único (hash SHA-256) baseado na URL limpa da vaga
    ou na combinação Titulo + Empresa caso a URL não esteja disponível.
    """
    cleaned = clean_url(url)
    if cleaned:
        key = cleaned
    else:
        key = f"{title.strip().lower()}::{company.strip().lower()}"

    return hashlib.sha256(key.encode("utf-8")).hexdigest()


class JobStorage:
    """
    Gerencia a persistência de vagas já processadas em formato JSON,
    com suporte a limite FIFO (máximo de registros) e verificação O(1).
    """

    def __init__(self, file_path: Path | str = SEEN_JOBS_PATH, max_records: int = 2000):
        self.file_path = Path(file_path)
        self.max_records = max_records
        self.seen_jobs: list[str] = []
        self._seen_set: set[str] = set()
        self.load()

    def load(self) -> list[str]:
        """
        Carrega o histórico de identificadores do arquivo JSON.
        Se o arquivo não existir ou estiver corrompido, inicializa uma lista vazia.
        """
        if not self.file_path.exists():
            self.seen_jobs = []
            self._seen_set = set()
            return self.seen_jobs

        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            if isinstance(data, list):
                # Suporta tanto lista de strings (IDs) quanto lista de dicts com chave 'id'
                normalized: list[str] = []
                for item in data:
                    if isinstance(item, str):
                        normalized.append(item)
                    elif isinstance(item, dict) and "id" in item:
                        normalized.append(str(item["id"]))
                self.seen_jobs = normalized[-self.max_records:]
                self._seen_set = set(self.seen_jobs)
            else:
                logger.warning(f"Formato inesperado em {self.file_path}. Esperava lista.")
                self.seen_jobs = []
                self._seen_set = set()
        except Exception as e:
            logger.error(f"Falha ao carregar {self.file_path}: {e}")
            self.seen_jobs = []
            self._seen_set = set()

        return self.seen_jobs

    def save(self) -> None:
        """
        Salva o histórico de IDs no arquivo JSON, aplicando a política FIFO.
        """
        try:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            # Garante política FIFO antes de salvar
            if len(self.seen_jobs) > self.max_records:
                self.seen_jobs = self.seen_jobs[-self.max_records:]
                self._seen_set = set(self.seen_jobs)

            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self.seen_jobs, f, indent=2, ensure_ascii=False)
            logger.info(f"Histórico de vagas salvo com sucesso em {self.file_path} ({len(self.seen_jobs)} registros).")
        except Exception as e:
            logger.error(f"Erro ao salvar histórico de vagas em {self.file_path}: {e}")
            raise

    def is_job_seen(self, job_id: str) -> bool:
        """
        Verifica se o identificador da vaga já foi registrado.
        """
        return job_id in self._seen_set

    def mark_job_as_seen(self, job_id: str) -> bool:
        """
        Registra a vaga como vista no histórico em memória.
        Retorna True se for inédita e adicionada, False se já tiver sido vista antes.
        """
        if not job_id:
            return False

        if job_id in self._seen_set:
            return False

        self.seen_jobs.append(job_id)
        self._seen_set.add(job_id)

        # Trunca se ultrapassar o limite FIFO
        if len(self.seen_jobs) > self.max_records:
            removed = self.seen_jobs.pop(0)
            if removed not in self.seen_jobs:
                self._seen_set.discard(removed)

        return True


# Instância padrão para uso simplificado como módulo
_default_storage = JobStorage()


def is_job_seen(job_id: str) -> bool:
    """Verifica se o job_id já foi visto na persistência padrão."""
    return _default_storage.is_job_seen(job_id)


def mark_job_as_seen(job_id: str) -> bool:
    """Marca o job_id como visto na persistência padrão."""
    return _default_storage.mark_job_as_seen(job_id)


def save_seen_jobs() -> None:
    """Persiste as vagas vistas no arquivo configurado."""
    _default_storage.save()


def load_seen_jobs() -> list[str]:
    """Recarrega a lista de vagas vistas do arquivo configurado."""
    return _default_storage.load()

