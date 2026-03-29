import html
import logging
import re
from typing import List
from urllib.parse import urljoin

import feedparser
import requests
from bs4 import BeautifulSoup

from src.models import JobOpportunity

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}

DEFAULT_TIMEOUT = 12

# Palavras-chave positivas para seleção preliminar
WEB3_POSITIVE_KEYWORDS = [
    "junior",
    "júnior",
    "jr",
    "intern",
    "internship",
    "estágio",
    "estagio",
    "entry level",
    "entry-level",
    "trainee",
    "bounty",
    "bounties",
    "grant",
    "grants",
    "freelance",
    "smart contract",
    "smart contracts",
    "solidity",
    "rust",
    "web3 security",
    "audit",
    "security",
    "security researcher",
]

# Palavras-chave negativas no título para descarte precoce (seniores e áreas não-técnicas)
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
    r"\baccounting\b",
    r"\baccountant\b",
    r"\bproperty\b",
    r"\brecruiter\b",
    r"\btalent acquisition\b",
    r"\bsales\b",
    r"\bmarketing\b",
    r"\bsocial media\b",
    r"\bcopywriter\b",
    r"\blegal\b",
    r"\bcounsel\b",
]


def clean_html_text(raw_html: str) -> str:
    """Extrai texto limpo de um trecho HTML."""
    if not raw_html:
        return ""
    try:
        soup = BeautifulSoup(raw_html, "html.parser")
        return soup.get_text(separator=" ", strip=True)
    except Exception:
        return re.sub(r"<[^>]+>", " ", raw_html).strip()


def matches_web3_filter(title: str, text: str = "", allow_all_levels: bool = False) -> bool:
    """
    Verifica se a oportunidade é relevante para Web3/Blockchain e compatível com perfil júnior/bounties.
    """
    title_lower = title.lower()
    full_text_lower = f"{title_lower} {text.lower()}"

    # Rejeita cargos seniores explícitos no título
    for neg_regex in NEGATIVE_TITLE_KEYWORDS:
        if re.search(neg_regex, title_lower):
            return False

    if allow_all_levels:
        return True

    # Verifica se contém ao menos uma palavra-chave positiva
    for kw in WEB3_POSITIVE_KEYWORDS:
        if kw in full_text_lower:
            return True

    return False


def detect_work_model(text: str) -> str:
    """Classifica o modelo de trabalho a partir do texto."""
    text_lower = text.lower()
    if any(k in text_lower for k in ["híbrido", "hibrido", "hybrid"]):
        return "Híbrido"
    if any(k in text_lower for k in ["presencial", "onsite", "on-site"]):
        return "Presencial"
    return "Remoto"


def detect_job_type(title: str, description: str = "") -> str:
    """Classifica o tipo de vaga (Estágio, Júnior, Bounty, Bolsa, Freelance)."""
    combined = f"{title.lower()} {description.lower()}"
    if any(k in combined for k in ["intern", "internship", "estágio", "estagio"]):
        return "Estágio"
    if any(k in combined for k in ["bounty", "bounties"]):
        return "Bounty"
    if any(k in combined for k in ["grant", "bolsa", "fomento"]):
        return "Bolsa"
    if "freelance" in combined:
        return "Freelance"
    return "Júnior"


def fetch_cryptojobslist() -> List[JobOpportunity]:
    """Coleta vagas do feed RSS oficial do CryptoJobsList."""
    jobs: List[JobOpportunity] = []
    feed_url = "https://cryptojobslist.com/feed.xml"

    try:
        feed = feedparser.parse(feed_url, agent=USER_AGENT)
        for entry in feed.entries:
            title = html.unescape(entry.get("title", "")).strip()
            link = entry.get("link", "").strip()
            summary = clean_html_text(entry.get("summary", ""))

            if not title or not link:
                continue

            # Extrai empresa do título ou link (muitos títulos terminam com 'at Empresa')
            company = "CryptoJobsList Partner"
            if " at " in title:
                parts = title.split(" at ")
                job_title = parts[0].strip()
                company = parts[-1].strip()
            else:
                job_title = title

            if matches_web3_filter(job_title, summary):
                jobs.append(
                    JobOpportunity(
                        title=job_title,
                        company=company,
                        category="Web3",
                        job_type=detect_job_type(job_title, summary),
                        work_model=detect_work_model(f"{title} {summary}"),
                        description=summary[:500],
                        url=link,
                        source="CryptoJobsList",
                    )
                )
    except Exception as e:
        logger.error(f"Erro silencioso ao coletar CryptoJobsList: {e}")

    logger.info(f"CryptoJobsList: {len(jobs)} vagas pré-filtradas encontradas.")
    return jobs


def fetch_cryptocurrencyjobs() -> List[JobOpportunity]:
    """Coleta vagas do feed RSS do CryptocurrencyJobs."""
    jobs: List[JobOpportunity] = []
    feed_url = "https://cryptocurrencyjobs.co/index.xml"

    try:
        feed = feedparser.parse(feed_url, agent=USER_AGENT)
        for entry in feed.entries:
            title = html.unescape(entry.get("title", "")).strip()
            link = entry.get("link", "").strip()
            summary = clean_html_text(entry.get("summary", ""))

            if not title or not link:
                continue

            company = "Web3 Project"
            if " at " in title:
                parts = title.split(" at ")
                job_title = parts[0].strip()
                company = parts[-1].strip()
            else:
                job_title = title

            if matches_web3_filter(job_title, summary):
                jobs.append(
                    JobOpportunity(
                        title=job_title,
                        company=company,
                        category="Web3",
                        job_type=detect_job_type(job_title, summary),
                        work_model=detect_work_model(f"{title} {summary}"),
                        description=summary[:500],
                        url=link,
                        source="CryptocurrencyJobs",
                    )
                )
    except Exception as e:
        logger.error(f"Erro silencioso ao coletar CryptocurrencyJobs: {e}")

    logger.info(f"CryptocurrencyJobs: {len(jobs)} vagas pré-filtradas encontradas.")
    return jobs


def fetch_web3_career() -> List[JobOpportunity]:
    """Realiza scraping leve das seções de estágio e entry-level da Web3.career."""
    jobs: List[JobOpportunity] = []
    urls_to_scrape = [
        "https://web3.career/entry-level-jobs",
        "https://web3.career/intern-jobs",
    ]

    for target_url in urls_to_scrape:
        try:
            resp = requests.get(target_url, headers=DEFAULT_HEADERS, timeout=DEFAULT_TIMEOUT)
            if resp.status_code != 200:
                logger.warning(f"Web3.career ({target_url}) retornou status {resp.status_code}")
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            rows = soup.find_all("tr", class_="table_row")

            for row in rows:
                h2 = row.find("h2")
                if not h2:
                    continue
                title = h2.get_text(strip=True)

                h3 = row.find("h3")
                company = h3.get_text(strip=True) if h3 else "Web3 Startup"

                link_el = row.find("a", href=True)
                if not link_el:
                    continue
                rel_url = link_el["href"]
                job_url = urljoin("https://web3.career", rel_url)

                row_text = row.get_text(separator=" ", strip=True)

                # Por ser seção dedicada de entry-level/intern, permitimos os níveis, mas ainda barramos seniores
                if matches_web3_filter(title, row_text, allow_all_levels=True):
                    jobs.append(
                        JobOpportunity(
                            title=title,
                            company=company,
                            category="Web3",
                            job_type=detect_job_type(title, row_text),
                            work_model=detect_work_model(row_text),
                            description=row_text[:400],
                            url=job_url,
                            source="Web3.career",
                        )
                    )
        except Exception as e:
            logger.error(f"Erro silencioso ao coletar Web3.career ({target_url}): {e}")

    logger.info(f"Web3.career: {len(jobs)} vagas encontradas.")
    return jobs


def fetch_superteam_earn() -> List[JobOpportunity]:
    """Coleta Bounties e Grants da API pública do Superteam Earn."""
    jobs: List[JobOpportunity] = []
    api_url = "https://earn.superteam.fun/api/listings"

    try:
        resp = requests.get(api_url, headers=DEFAULT_HEADERS, timeout=DEFAULT_TIMEOUT)
        if resp.status_code != 200:
            logger.warning(f"Superteam Earn retornou status {resp.status_code}")
            return jobs

        listings = resp.json()
        if not isinstance(listings, list):
            return jobs

        for item in listings:
            title = item.get("title", "").strip()
            slug = item.get("slug", "").strip()
            if not title or not slug:
                continue

            item_type = item.get("type", "bounty").capitalize()
            sponsor_info = item.get("sponsor")
            company = "Superteam Ecosystem"
            if isinstance(sponsor_info, dict) and sponsor_info.get("name"):
                company = sponsor_info.get("name")

            reward = item.get("rewardAmount")
            token = item.get("token", "USDC")
            reward_str = f"Recompensa: {reward} {token}" if reward else ""

            listing_url = f"https://superteam.fun/earn/listing/{slug}"
            description = f"{reward_str} | Tipo: {item_type}".strip()

            jobs.append(
                JobOpportunity(
                    title=title,
                    company=company,
                    category="Web3",
                    job_type=detect_job_type(title, item_type),
                    work_model="Remoto",
                    description=description,
                    url=listing_url,
                    source="Superteam Earn",
                )
            )
    except Exception as e:
        logger.error(f"Erro silencioso ao coletar Superteam Earn: {e}")

    logger.info(f"Superteam Earn: {len(jobs)} oportunidades encontradas.")
    return jobs


def scrape_web3_jobs() -> List[JobOpportunity]:
    """
    Função principal do coletor Web3.
    Executa todas as fontes, elimina duplicidades internas e retorna lista de JobOpportunity.
    """
    logger.info("Iniciando coleta de oportunidades Web3, Blockchain e DAOs...")
    all_jobs: List[JobOpportunity] = []
    seen_ids = set()

    sources = [
        ("Web3.career", fetch_web3_career),
        ("Superteam Earn", fetch_superteam_earn),
        ("CryptoJobsList", fetch_cryptojobslist),
        ("CryptocurrencyJobs", fetch_cryptocurrencyjobs),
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

    logger.info(f"Coleta Web3 finalizada. Total de {len(all_jobs)} oportunidades únicas capturadas.")
    return all_jobs
