import html
import logging
import re
from typing import List
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from src.models import JobOpportunity

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json,text/html,*/*",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

DEFAULT_TIMEOUT = 12

# Palavras-chave positivas para identificar oportunidades de Cibersegurança e vagas tech alvo
CYBER_KEYWORDS = [
    r"\bsecurity\b",
    r"\bcyber\b",
    r"\bcybersecurity\b",
    r"\bcibersegurança\b",
    r"\bciber\b",
    r"\bsegurança\b",
    r"\bseguranca\b",
    r"\bpentest\b",
    r"\bpentester\b",
    r"\bpenetration\b",
    r"\bsoc\b",
    r"\bappsec\b",
    r"\binfosec\b",
    r"\bdevsecops\b",
    r"\bvulnerabilidade\b",
    r"\bvulnerability\b",
    r"\bred team\b",
    r"\bblue team\b",
    r"\bsiem\b",
    r"\bthreat\b",
    r"\bforensics\b",
    r"\bforense\b",
    r"\bmalware\b",
    r"\bincident response\b",
    r"\bgrc\b",
    r"\bowasp\b",
    r"\blgpd\b",
]

# Palavras-chave negativas no título para descarte de cargos incompatíveis
NEGATIVE_TITLE_KEYWORDS = [
    r"\bsenior\b",
    r"\bsênior\b",
    r"\bsr\.?\b",
    r"\bstaff\b",
    r"\blead\b",
    r"\bprincipal\b",
    r"\bdirector\b",
    r"\bhead of\b",
    r"\bvp\b",
    r"\bvice president\b",
    r"\bespecialista\b",
    r"\bpleno\b",
    r"\bmid-level\b",
    r"\bexpert\b",
]


def clean_html_text(raw_html: str) -> str:
    """Extrai texto legível e sem tags HTML."""
    if not raw_html:
        return ""
    try:
        soup = BeautifulSoup(raw_html, "html.parser")
        return soup.get_text(separator=" ", strip=True)
    except Exception:
        return re.sub(r"<[^>]+>", " ", raw_html).strip()


def is_negative_title(title: str) -> bool:
    """Verifica se o título contém palavras-chave seniores ou plenas indesejadas."""
    title_lower = title.lower()
    for neg_regex in NEGATIVE_TITLE_KEYWORDS:
        if re.search(neg_regex, title_lower):
            return True
    return False


def matches_cyber_keywords(text: str) -> bool:
    """Verifica se o texto contém termos de Cibersegurança via regex de limites de palavras."""
    text_lower = text.lower()
    for regex in CYBER_KEYWORDS:
        if re.search(regex, text_lower):
            return True
    return False


def detect_work_model(text: str) -> str:
    """Classifica o modelo de trabalho (Remoto, Híbrido, Presencial)."""
    text_lower = text.lower()
    if any(k in text_lower for k in ["híbrido", "hibrido", "hybrid"]):
        return "Híbrido"
    if any(k in text_lower for k in ["presencial", "onsite", "on-site", "alocado"]):
        return "Presencial"
    if any(k in text_lower for k in ["remoto", "remote"]):
        return "Remoto"
    return "Remoto"


def detect_job_type(title: str, description: str = "") -> str:
    """Classifica o tipo de vaga (Estágio, Júnior, Freelance, Bolsa)."""
    combined = f"{title.lower()} {description.lower()}"
    if any(k in combined for k in ["estágio", "estagio", "intern", "internship", "trainee"]):
        return "Estágio"
    if any(k in combined for k in ["bolsa", "fomento", "pesquisa", "fellowship"]):
        return "Bolsa"
    if "freelance" in combined:
        return "Freelance"
    return "Júnior"


def extract_company_from_title(title: str, default: str = "Empresa Confidencial") -> str:
    """Tenta extrair o nome da empresa a partir de padrões comuns no título."""
    patterns = [
        r"\s+na\s+([A-Za-z0-9À-ÿ\.\-\_ ]+)$",
        r"\s+no\s+([A-Za-z0-9À-ÿ\.\-\_ ]+)$",
        r"\s+-\s+([A-Za-z0-9À-ÿ\.\-\_ ]+)$",
        r"\s+\|\s+([A-Za-z0-9À-ÿ\.\-\_ ]+)$",
    ]
    for pat in patterns:
        match = re.search(pat, title.strip(), re.IGNORECASE)
        if match:
            extracted = match.group(1).strip()
            # Valida se não é uma palavra-chave como 'Remoto' ou 'São Paulo'
            if len(extracted) > 1 and extracted.lower() not in ["remoto", "pj", "clt", "brasil"]:
                return extracted
    return default


def fetch_remotive_jobs() -> List[JobOpportunity]:
    """Coleta vagas de cibersegurança da API pública do Remotive."""
    jobs: List[JobOpportunity] = []
    queries = ["security", "cyber"]

    for q in queries:
        url = f"https://remotive.com/api/remote-jobs?search={quote_plus(q)}"
        try:
            resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=DEFAULT_TIMEOUT)
            if resp.status_code != 200:
                logger.warning(f"Remotive search={q} retornou status {resp.status_code}")
                continue

            data = resp.json()
            raw_jobs = data.get("jobs", [])

            for item in raw_jobs:
                title = item.get("title", "").strip()
                if not title or is_negative_title(title):
                    continue

                desc = clean_html_text(item.get("description", ""))
                company = item.get("company_name", "Remotive Partner").strip()
                job_url = item.get("url", "").strip()

                if not job_url:
                    continue

                if matches_cyber_keywords(f"{title} {desc}"):
                    jobs.append(
                        JobOpportunity(
                            title=title,
                            company=company,
                            category="Cybersecurity",
                            job_type=detect_job_type(title, desc),
                            work_model=detect_work_model(f"{title} {desc}"),
                            description=desc[:500],
                            url=job_url,
                            source="Remotive",
                        )
                    )
        except Exception as e:
            logger.error(f"Erro silencioso ao coletar Remotive ({q}): {e}")

    logger.info(f"Remotive: {len(jobs)} vagas de cibersegurança encontradas.")
    return jobs


def fetch_arbeitnow_jobs() -> List[JobOpportunity]:
    """Coleta vagas de cibersegurança da API pública do Arbeitnow."""
    jobs: List[JobOpportunity] = []
    url = "https://www.arbeitnow.com/api/job-board-api"

    try:
        resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=DEFAULT_TIMEOUT)
        if resp.status_code != 200:
            logger.warning(f"Arbeitnow retornou status {resp.status_code}")
            return jobs

        data = resp.json()
        raw_jobs = data.get("data", [])

        for item in raw_jobs:
            title = item.get("title", "").strip()
            if not title or is_negative_title(title):
                continue

            tags = item.get("tags", [])
            tags_text = " ".join(tags)
            desc = clean_html_text(item.get("description", ""))

            # Valida pertinência em cibersegurança
            if matches_cyber_keywords(f"{title} {tags_text}"):
                company = item.get("company_name", "Arbeitnow Partner").strip()
                job_url = item.get("url", "").strip()
                if not job_url:
                    continue

                is_remote = item.get("remote", False)
                work_model = "Remoto" if is_remote else detect_work_model(f"{title} {desc}")

                jobs.append(
                    JobOpportunity(
                        title=title,
                        company=company,
                        category="Cybersecurity",
                        job_type=detect_job_type(title, desc),
                        work_model=work_model,
                        description=desc[:500],
                        url=job_url,
                        source="Arbeitnow",
                    )
                )
    except Exception as e:
        logger.error(f"Erro silencioso ao coletar Arbeitnow: {e}")

    logger.info(f"Arbeitnow: {len(jobs)} vagas de cibersegurança encontradas.")
    return jobs


def fetch_github_issues_jobs() -> List[JobOpportunity]:
    """
    Coleta vagas em repositórios brasileiros de vagas via GitHub Issues API.
    Filtra por termos de Segurança, Pentest, SOC, AppSec e Estágio/Júnior.
    """
    jobs: List[JobOpportunity] = []
    target_repos = [
        "backend-br/vagas",
        "frontendbr/vagas",
        "qa-brasil/vagas",
    ]

    collected_issues = []
    for repo in target_repos:
        repo_issues = []
        # Tenta buscar diretamente por palavras-chave relevantes no repositório
        search_query = f"repo:{repo} is:open (segurança OR security OR estágio OR junior OR júnior)"
        search_url = f"https://api.github.com/search/issues?q={quote_plus(search_query)}&sort=created&order=desc&per_page=30"

        try:
            resp = requests.get(search_url, headers=DEFAULT_HEADERS, timeout=DEFAULT_TIMEOUT)
            if resp.status_code == 200:
                repo_issues = resp.json().get("items", [])
            else:
                logger.warning(f"GitHub Search API para {repo} retornou {resp.status_code}. Aplicando fallback de listagem direta.")
        except Exception as e:
            logger.warning(f"Erro na busca do repositório {repo}: {e}. Aplicando fallback.")

        # Fallback para listagem direta de issues se a busca falhar
        if not repo_issues:
            try:
                direct_url = f"https://api.github.com/repos/{repo}/issues?state=open&sort=created&direction=desc&per_page=30"
                r = requests.get(direct_url, headers=DEFAULT_HEADERS, timeout=DEFAULT_TIMEOUT)
                if r.status_code == 200:
                    repo_issues = r.json()
            except Exception as e:
                logger.error(f"Erro no fallback do repositório {repo}: {e}")

        if isinstance(repo_issues, list):
            collected_issues.extend(repo_issues)

    for issue in collected_issues:
        title = html.unescape(issue.get("title", "")).strip()
        if not title or is_negative_title(title):
            continue

        labels_list = [l.get("name", "") for l in issue.get("labels", []) if isinstance(l, dict)]
        labels_str = " ".join(labels_list)
        body = issue.get("body", "") or ""
        body_clean = clean_html_text(body)

        # Rejeita se tiver labels explícitas de Sênior/Pleno, a menos que também tenha Júnior ou Estágio
        is_senior_label = any(re.search(neg, labels_str, re.IGNORECASE) for neg in [r"\bsênior\b", r"\bsenior\b", r"\bpleno\b", r"\bespecialista\b"])
        has_entry_label = any(re.search(pos, labels_str, re.IGNORECASE) for pos in [r"\bjúnior\b", r"\bjunior\b", r"\bestágio\b", r"\bestagio\b"])
        if is_senior_label and not has_entry_label:
            continue

        combined_text = f"{title} {labels_str} {body_clean[:600]}"
        is_cyber = matches_cyber_keywords(f"{title} {labels_str}") or matches_cyber_keywords(body_clean[:600])
        is_entry_level = any(
            re.search(kw, f"{title} {labels_str}", re.IGNORECASE)
            for kw in [
                r"\bestágio\b",
                r"\bestagio\b",
                r"\bintern\b",
                r"\binternship\b",
                r"\bjúnior\b",
                r"\bjunior\b",
                r"\bjr\b",
                r"\btrainee\b",
                r"\bearly career\b",
            ]
        )

        # Deve ser de Cibersegurança OU Estágio/Júnior em tecnologia
        if is_cyber or is_entry_level:
            html_url = issue.get("html_url", "")
            if not html_url:
                continue

            company = extract_company_from_title(title, default=issue.get("user", {}).get("login", "GitHub Community"))
            category = "Cybersecurity" if is_cyber else "Tech Geral"

            jobs.append(
                JobOpportunity(
                    title=title,
                    company=company,
                    category=category,
                    job_type=detect_job_type(title, labels_str),
                    work_model=detect_work_model(f"{title} {labels_str}"),
                    description=body_clean[:500],
                    url=html_url,
                    source="GitHub Issues (BR)",
                )
            )

    logger.info(f"GitHub Issues: {len(jobs)} vagas capturadas.")
    return jobs


def scrape_cyber_jobs() -> List[JobOpportunity]:
    """
    Função principal do coletor de Cibersegurança e Agregadores Tech.
    Executa Remotive, Arbeitnow e GitHub Issues, aplicando filtro de unicidade.
    """
    logger.info("Iniciando coleta de oportunidades de Cibersegurança...")
    all_jobs: List[JobOpportunity] = []
    seen_ids = set()

    sources = [
        ("Remotive", fetch_remotive_jobs),
        ("Arbeitnow", fetch_arbeitnow_jobs),
        ("GitHub Issues", fetch_github_issues_jobs),
    ]

    for name, fetcher in sources:
        try:
            source_jobs = fetcher()
            for job in source_jobs:
                if job.id not in seen_ids:
                    seen_ids.add(job.id)
                    all_jobs.append(job)
        except Exception as e:
            logger.error(f"Erro inesperado no coletor {name}: {e}")

    logger.info(f"Coleta de Cibersegurança finalizada. Total de {len(all_jobs)} oportunidades únicas capturadas.")
    return all_jobs
