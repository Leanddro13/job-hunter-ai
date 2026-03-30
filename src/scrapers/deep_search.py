import logging
import re
from typing import List, Optional
from urllib.parse import parse_qs, urlparse

import requests

try:
    from ddgs import DDGS
    from ddgs.exceptions import DDGSException
except ImportError:
    from duckduckgo_search import DDGS
    from duckduckgo_search.exceptions import DuckDuckGoSearchException as DDGSException

from src.config import GOOGLE_CSE_ID, GOOGLE_SEARCH_API_KEY, sanitize_log_message
from src.models import JobOpportunity
from src.services.storage import clean_url

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 12

# Queries avançadas de busca (Google Dorks)
DORK_BOLSAS = (
    'site:.gov.br OR site:.edu.br OR site:cnpq.br OR site:fapesp.br '
    '("edital" OR "bolsa" OR "fomento") ("cibersegurança" OR "segurança da informação" OR "blockchain")'
)

DORK_ATS_BRASIL = (
    'site:gupy.io OR site:linkedin.com/jobs ("estágio" OR "júnior" OR "junior") '
    '("cibersegurança" OR "segurança da informação" OR "pentest" OR "SOC" OR "blockchain")'
)

# Sub-dorks otimizadas para DDGS (evitam excesso de operadores booleanos complexos no DuckDuckGo)
DDGS_DORKS = [
    ("Bolsa", 'site:fapesp.br bolsa ("cibersegurança" OR "segurança da informação" OR blockchain)'),
    ("Bolsa", 'site:cnpq.br bolsa ("cibersegurança" OR "segurança da informação")'),
    ("Bolsa", 'site:.edu.br edital bolsa ("cibersegurança" OR blockchain)'),
    ("Cybersecurity", 'site:gupy.io (estágio OR junior) ("cibersegurança" OR "segurança da informação" OR pentest)'),
    ("Cybersecurity", 'site:linkedin.com/jobs (estágio OR junior) ("cibersegurança" OR "segurança da informação")'),
    ("Web3", 'site:gupy.io ("smart contract" OR blockchain OR web3)'),
]

# Palavras-chave negativas no título para eliminar vagas seniores/plenas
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
]


def is_job_search_index(url: str) -> bool:
    """Verifica se a URL é apenas uma página genérica de busca em vez de uma oportunidade real."""
    url_lower = url.lower()
    if "/job-search/" in url_lower:
        return True
    if url_lower.rstrip("/").endswith("gupy.io"):
        return True
    if "linkedin.com/jobs/search" in url_lower:
        return True
    return False


def is_negative_title(title: str) -> bool:
    """Rejeita títulos que indicam nível pleno ou sênior."""
    title_lower = title.lower()
    for neg_regex in NEGATIVE_TITLE_KEYWORDS:
        if re.search(neg_regex, title_lower):
            return True
    return False


def extract_company_from_result(title: str, url: str) -> str:
    """Deduz a empresa ou órgão responsável a partir do link e do título."""
    parsed = urlparse(url)
    domain = parsed.netloc.lower()

    if "fapesp.br" in domain:
        return "FAPESP"
    if "cnpq.br" in domain:
        return "CNPq"
    if "capes.gov.br" in domain:
        return "CAPES"

    # Extrai subdomínio da Gupy (ex: sidi.gupy.io -> SiDi)
    if "gupy.io" in domain:
        subdomain = domain.split(".gupy.io")[0].replace("www.", "")
        if subdomain and subdomain != "portal":
            return subdomain.replace("-", " ").capitalize()

    # Tenta extrair do título separador "|" ou "-"
    if " - " in title:
        parts = title.split(" - ")
        candidate = parts[-1].split("|")[0].strip()
        if len(candidate) > 2 and "gupy" not in candidate.lower():
            return candidate

    if ".edu.br" in domain:
        return "Universidade Pública (.edu.br)"
    if ".gov.br" in domain:
        return "Órgão Governamental (.gov.br)"

    return "Empresa / Instituição"


def classify_category(title: str, snippet: str, url: str) -> str:
    """Classifica se a oportunidade é de Bolsa, Web3 ou Cybersecurity."""
    combined = f"{title.lower()} {snippet.lower()} {url.lower()}"
    if any(k in combined for k in ["bolsa", "edital", "fomento", "fapesp", "cnpq", "pibic"]):
        return "Bolsa"
    if any(k in combined for k in ["blockchain", "web3", "solidity", "smart contract"]):
        return "Web3"
    return "Cybersecurity"


def classify_job_type(title: str, snippet: str, category: str) -> str:
    """Identifica o tipo de oportunidade."""
    if category == "Bolsa":
        return "Bolsa"
    combined = f"{title.lower()} {snippet.lower()}"
    if any(k in combined for k in ["estágio", "estagio", "intern", "internship"]):
        return "Estágio"
    if "bounty" in combined:
        return "Bounty"
    if "freelance" in combined:
        return "Freelance"
    return "Júnior"


def detect_work_model(text: str) -> str:
    """Classifica o modelo de trabalho."""
    text_lower = text.lower()
    if any(k in text_lower for k in ["híbrido", "hibrido", "hybrid"]):
        return "Híbrido"
    if any(k in text_lower for k in ["presencial", "onsite", "on-site"]):
        return "Presencial"
    if any(k in text_lower for k in ["remoto", "remote", "home office"]):
        return "Remoto"
    return "Híbrido / A combinar"


def search_google_cse(query: str, date_restrict: str = "w1") -> List[dict]:
    """
    Executa busca avançada utilizando a Google Custom Search JSON API.
    date_restrict='w1' busca resultados da última semana (ou 'd1' para últimas 24h).
    """
    if not GOOGLE_SEARCH_API_KEY or not GOOGLE_CSE_ID:
        logger.info("Chaves do Google Custom Search não configuradas. Utilizando fallback do DuckDuckGo.")
        return []

    url = "https://www.googleapis.com/customsearch/v1"
    params = {
        "key": GOOGLE_SEARCH_API_KEY,
        "cx": GOOGLE_CSE_ID,
        "q": query,
        "num": 10,
        "dateRestrict": date_restrict,
    }

    try:
        resp = requests.get(url, params=params, timeout=DEFAULT_TIMEOUT)
        if resp.status_code == 200:
            data = resp.json()
            items = data.get("items", [])
            logger.info(f"Google CSE retornou {len(items)} resultados para a query.")
            return [
                {
                    "title": item.get("title", ""),
                    "url": item.get("link", ""),
                    "snippet": item.get("snippet", ""),
                    "source": "Google CSE",
                }
                for item in items
            ]
        else:
            safe_body = sanitize_log_message(resp.text[:150])
            logger.warning(f"Google CSE retornou status {resp.status_code}: {safe_body}")
    except Exception as e:
        logger.error(f"Erro na requisição Google CSE: {sanitize_log_message(str(e))}")

    return []


def search_ddgs(query: str, max_results: int = 5, timelimit: Optional[str] = "w") -> List[dict]:
    """
    Executa busca alternativa utilizando o motor do DuckDuckGo Search (sem custo de API).
    """
    results: List[dict] = []
    try:
        with DDGS() as ddgs:
            # Tenta inicialmente com restrição de tempo (última semana)
            try:
                raw = list(ddgs.text(query, max_results=max_results, timelimit=timelimit))
            except DDGSException:
                # Se não houver resultados com timelimit estrito, pesquisa sem restrição de data
                raw = list(ddgs.text(query, max_results=max_results))

            for r in raw:
                results.append(
                    {
                        "title": r.get("title", ""),
                        "url": r.get("href", ""),
                        "snippet": r.get("body", ""),
                        "source": "DuckDuckGo Deep Search",
                    }
                )
    except Exception as e:
        logger.warning(f"Erro na busca DuckDuckGo para '{query[:40]}...': {e}")

    return results


def scrape_deep_search_jobs() -> List[JobOpportunity]:
    """
    Função principal do motor de Deep Search.
    Executa buscas avançadas via Google CSE (quando configurado) ou DDGS como fallback/complementar.
    Retorna lista padronizada de JobOpportunity.
    """
    logger.info("Iniciando Deep Search (Bolsas, Editais, Gupy, LinkedIn)...")
    opportunities: List[JobOpportunity] = []
    seen_urls = set()

    # 1. Tenta executar via Google Custom Search se as credenciais estiverem disponíveis
    google_queries = [
        ("Bolsas", DORK_BOLSAS),
        ("ATS", DORK_ATS_BRASIL),
    ]

    used_google = False
    for label, dork in google_queries:
        cse_results = search_google_cse(dork, date_restrict="w1")
        if cse_results:
            used_google = True
            for res in cse_results:
                url = clean_url(res.get("url", ""))
                title = res.get("title", "").strip()
                snippet = res.get("snippet", "").strip()

                if (
                    not url
                    or not url.startswith(("http://", "https://"))
                    or url in seen_urls
                    or is_job_search_index(url)
                    or is_negative_title(title)
                ):
                    continue

                seen_urls.add(url)
                category = classify_category(title, snippet, url)
                job_type = classify_job_type(title, snippet, category)
                company = extract_company_from_result(title, url)

                try:
                    opportunities.append(
                        JobOpportunity(
                            title=title,
                            company=company,
                            category=category,
                            job_type=job_type,
                            work_model=detect_work_model(f"{title} {snippet}"),
                            description=snippet[:500],
                            url=url,
                            source=res.get("source", "Google CSE"),
                        )
                    )
                except Exception as val_err:
                    logger.debug(f"Resultado ignorado na validação Pydantic ({url}): {val_err}")

    # 2. Se Google não estiver configurado ou retornou vazio, roda o motor DDGS gratuito
    if not used_google or len(opportunities) < 3:
        logger.info("Executando consultas complementares via DuckDuckGo Search...")
        for category_hint, dork in DDGS_DORKS:
            ddgs_results = search_ddgs(dork, max_results=3, timelimit="w")
            for res in ddgs_results:
                url = clean_url(res.get("url", ""))
                title = res.get("title", "").strip()
                snippet = res.get("snippet", "").strip()

                if (
                    not url
                    or not url.startswith(("http://", "https://"))
                    or url in seen_urls
                    or is_job_search_index(url)
                    or is_negative_title(title)
                ):
                    continue

                seen_urls.add(url)
                category = classify_category(title, snippet, url) or category_hint
                job_type = classify_job_type(title, snippet, category)
                company = extract_company_from_result(title, url)

                try:
                    opportunities.append(
                        JobOpportunity(
                            title=title,
                            company=company,
                            category=category,
                            job_type=job_type,
                            work_model=detect_work_model(f"{title} {snippet}"),
                            description=snippet[:500],
                            url=url,
                            source="DuckDuckGo Deep Search",
                        )
                    )
                except Exception as val_err:
                    logger.debug(f"Resultado DDGS ignorado na validação Pydantic ({url}): {val_err}")

    logger.info(f"Deep Search concluído com {len(opportunities)} oportunidades únicas encontradas.")
    return opportunities

