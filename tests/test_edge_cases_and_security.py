import io
import json
import logging
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from src.config import SecretSanitizingFilter, sanitize_log_message
from src.models import (
    JobOpportunity,
    MatchAnalysis,
    extract_location_restriction,
    parse_dirty_llm_json,
)
from src.services.ai_analyzer import (
    GeminiAnalyzer,
    check_eligibility_constraints,
    mock_analyze_job,
)
from src.services.storage import JobStorage


# =====================================================================
# 1. Casos de Borda: Extração Geográfica e "Falso Remoto" (Pydantic + Regex)
# =====================================================================


@pytest.mark.parametrize(
    "title,description,work_model,expected_restriction",
    [
        (
            "Analista de Cibersegurança Júnior - Remoto",
            "Vaga 100% remota, porém apenas para residentes em SP.",
            "Remoto",
            "SP",
        ),
        (
            "Estágio em Segurança da Informação",
            "Modelo home office exclusivo para moradores de São Paulo.",
            "Remoto",
            "SP",
        ),
        (
            "DevSecOps Júnior (Remoto)",
            "Atuação remota. Necessário residir em Curitiba/PR para eventuais encontros.",
            "Remoto",
            "PR",
        ),
        (
            "Analista SOC N1 - 100% Remoto",
            "Oportunidade remota somente para residentes em SC ou PR.",
            "Remoto",
            "SC, PR",
        ),
        (
            "Smart Contract Security Intern (Remote)",
            "Full-time remote position (US Only). Must be eligible to work in the US.",
            "Remoto",
            "US",
        ),
        (
            "Junior Blockchain Developer",
            "Remote position - must reside in the European Union (EU Only).",
            "Remoto",
            "EU",
        ),
        (
            "[Híbrido - SP] Pentester Júnior",
            "Atuação híbrida 2x por semana na capital.",
            "Híbrido",
            "SP",
        ),
        (
            "Estágio em Redes e Segurança",
            "Trabalho Presencial em Florianópolis com bolsa auxílio.",
            "Presencial",
            "SC",
        ),
        (
            "Desenvolvedor Python Júnior - 100% Remoto",
            "Somos uma startup sediada em São Paulo, com vaga aberta para todo o Brasil!",
            "Remoto",
            None,
        ),
        (
            "Web3 Security Bounty Researcher",
            "Full remote worldwide. Open to contributors from any country.",
            "Remoto",
            None,
        ),
    ],
)
def test_geographic_restriction_edge_cases(
    title: str,
    description: str,
    work_model: str,
    expected_restriction: str | None,
):
    job = JobOpportunity(
        title=title,
        company="Tech Security Corp",
        category="Cybersecurity",
        work_model=work_model,
        description=description,
        url="https://techsecurity.example.com/jobs/42",
    )
    assert job.location_restriction == expected_restriction


def test_filter_rejects_remote_sp_only_for_candidate_outside_sp():
    curriculo_mg = (
        "Candidato Júnior em Cibersegurança e Python.\n"
        "* **Localização / Fuso:** Belo Horizonte - MG, Brasil\n"
        "* **Modelo de Trabalho Preferido:** Remoto"
    )
    job_sp_only = JobOpportunity(
        title="Estágio em Cibersegurança (Remoto)",
        company="Paulista Sec",
        category="Cybersecurity",
        job_type="Estágio",
        work_model="Remoto",
        description="Atuação em SOC e Python. Vaga remota apenas para residentes em SP.",
        url="https://paulistasec.com.br/vagas/estagio",
    )

    assert job_sp_only.location_restriction == "SP"
    is_eligible, reason = check_eligibility_constraints(job_sp_only, curriculo_mg)
    assert is_eligible is False
    assert "SP" in reason

    analysis = mock_analyze_job(job_sp_only, curriculo_mg)
    assert analysis.is_approved is False
    assert analysis.match_score < 60


def test_filter_approves_remote_sp_only_for_candidate_in_sp():
    curriculo_sp = (
        "Candidato Júnior em Cibersegurança, Pentest e Python.\n"
        "* **Localização / Fuso:** São Paulo - SP, Brasil\n"
        "* **Modelo de Trabalho Preferido:** Remoto ou Híbrido"
    )
    job_sp_only = JobOpportunity(
        title="Estágio em Cibersegurança e Pentest (Remoto)",
        company="Paulista Sec",
        category="Cybersecurity",
        job_type="Estágio",
        work_model="Remoto",
        description="Atuação com Python e Pentest. Remoto apenas para residentes em SP.",
        url="https://paulistasec.com.br/vagas/estagio",
    )

    is_eligible, _ = check_eligibility_constraints(job_sp_only, curriculo_sp)
    assert is_eligible is True

    analysis = mock_analyze_job(job_sp_only, curriculo_sp)
    assert analysis.is_approved is True
    assert analysis.match_score >= 60


def test_filter_rejects_hybrid_when_candidate_wants_remote_only():
    curriculo_remote_only = (
        "Desenvolvedor Python / Cibersegurança Júnior.\n"
        "* **Localização:** São Paulo - SP\n"
        "* **Modelo de Trabalho Preferido:** Apenas Remoto"
    )
    hybrid_job = JobOpportunity(
        title="Analista SOC Júnior [Híbrido - SP]",
        company="Corp SP",
        category="Cybersecurity",
        work_model="Híbrido",
        description="Monitoramento SIEM e Python 3x por semana no escritório.",
        url="https://corpsp.com.br/vagas/10",
    )

    is_eligible, reason = check_eligibility_constraints(hybrid_job, curriculo_remote_only)
    assert is_eligible is False
    assert "Híbrido" in reason

    analysis = mock_analyze_job(hybrid_job, curriculo_remote_only)
    assert analysis.is_approved is False


def test_gemini_analyzer_enforces_geo_constraint_even_if_llm_approves():
    """Garante que a trava determinística reprova falso remoto incompatível mesmo se o LLM der score alto."""
    analyzer = GeminiAnalyzer(api_key=None, rate_limit_seconds=0.0)
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.parsed = None
    mock_response.text = """```json
    {
      "match_score": 92,
      "job_type": "Estágio / Remoto",
      "area": "Cibersegurança",
      "company_or_org": "US Cyber Corp",
      "analysis_summary": "Excelente aderência técnica com Python e SOC.",
      "is_approved": true
    }
    ```"""
    mock_client.models.generate_content.return_value = mock_response
    analyzer.client = mock_client

    job_us_only = JobOpportunity(
        title="SOC Intern - Remote (US Only)",
        company="US Cyber Corp",
        category="Cybersecurity",
        description="Remote internship, must reside in the United States.",
        url="https://uscyber.example.com/intern",
    )
    curriculo_br = "Estudante de Cibersegurança. Localização: Recife - PE, Brasil."

    result = analyzer.analyze_job(job_us_only, curriculo_text=curriculo_br)
    assert result.is_approved is False
    assert result.match_score <= 45
    assert "US" in result.analysis_summary


# =====================================================================
# 2. Validação Estrita Pydantic v2 + Regex para Dados Sujos (Scraping & LLM)
# =====================================================================


def test_pydantic_sanitizes_dirty_html_from_scraping():
    dirty_job = JobOpportunity(
        title="  <h2>Estágio em <b>AppSec</b> &amp; Pentest</h2>\n\t ",
        company="<script>alert('xss')</script>  Cyber &amp; Co.  ",
        description="<p>Vaga com foco em   <b>OWASP</b>\n\ne automação em Python.</p>",
        url="  https://cyberco.example.com/vagas/99  ",
    )
    assert dirty_job.title == "Estágio em AppSec & Pentest"
    assert dirty_job.company == "Cyber & Co."
    assert dirty_job.description == "Vaga com foco em OWASP e automação em Python."
    assert dirty_job.url == "https://cyberco.example.com/vagas/99"


@pytest.mark.parametrize(
    "invalid_title,invalid_url",
    [
        ("<b>   </b>", "https://valid.example.com/job"),
        ("Analista SOC Jr", "javascript:alert(1)"),
        ("Analista SOC Jr", "not-a-valid-url"),
        ("Analista SOC Jr", ""),
    ],
)
def test_pydantic_rejects_invalid_scraped_payloads(invalid_title: str, invalid_url: str):
    with pytest.raises(ValidationError):
        JobOpportunity(title=invalid_title, url=invalid_url)


def test_parse_dirty_llm_json_with_markdown_and_string_score():
    dirty_llm_output = """
    Claro! Segue abaixo o JSON avaliado conforme solicitado:
    ```json
    {
        "match_score": "84%",
        "job_type": "<b>Júnior / Remoto</b>",
        "area": "Cibersegurança",
        "company_or_org": "SecOps   Brasil",
        "analysis_summary": "Boa compatibilidade   com Python e análise de vulnerabilidades.",
        "is_approved": true
    }
    ```
    Espero ter ajudado!
    """
    parsed = parse_dirty_llm_json(dirty_llm_output)
    assert isinstance(parsed, MatchAnalysis)
    assert parsed.match_score == 84
    assert parsed.job_type == "Júnior / Remoto"
    assert parsed.company_or_org == "SecOps Brasil"
    assert parsed.is_approved is True


# =====================================================================
# 3. Cache Anti-Duplicidade: Uso de `set` em Memória + Persistência JSON
# =====================================================================


def test_storage_loads_json_into_in_memory_set_for_fast_lookup():
    with tempfile.TemporaryDirectory() as tmpdir:
        json_path = Path(tmpdir) / "seen_jobs.json"
        initial_ids = ["hash_a", "hash_b", "hash_c"]
        json_path.write_text(json.dumps(initial_ids), encoding="utf-8")

        storage = JobStorage(file_path=json_path, max_records=3)

        # Confirma que a estrutura interna de busca O(1) é um set sincronizado com o JSON
        assert isinstance(storage._seen_set, set)
        assert storage._seen_set == {"hash_a", "hash_b", "hash_c"}
        assert storage.is_job_seen("hash_b") is True
        assert storage.is_job_seen("hash_d") is False

        # Ao inserir o 4º item com max_records=3, remove hash_a tanto da lista quanto do set
        storage.mark_job_as_seen("hash_d")
        assert "hash_a" not in storage._seen_set
        assert "hash_d" in storage._seen_set
        assert set(storage.seen_jobs) == storage._seen_set


# =====================================================================
# 4. Segurança do Pipeline: Sanitização de Logs contra Vazamento de Secrets
# =====================================================================


def test_log_sanitizer_masks_tokens_and_env_secrets(monkeypatch):
    fake_gemini = "AIzaSyFakeGeminiSecretKey1234567890abcd"
    fake_tg_token = "987654321:AAFakeTelegramBotSecretToken_XYZ123"
    fake_chat_id = "9988776655"

    monkeypatch.setenv("GEMINI_API_KEY", fake_gemini)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", fake_tg_token)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", fake_chat_id)

    raw_error = (
        f"ConnectionError: HTTPSConnectionPool(host='api.telegram.org', port=443): "
        f"Max retries exceeded with url: /bot{fake_tg_token}/sendMessage "
        f"(chat={fake_chat_id}, gemini={fake_gemini}, ?key=SuperSecretQueryKey)"
    )

    sanitized = sanitize_log_message(raw_error)
    assert fake_gemini not in sanitized
    assert fake_tg_token not in sanitized
    assert fake_chat_id not in sanitized
    assert "SuperSecretQueryKey" not in sanitized
    assert "[REDACTED" in sanitized

    # Valida atuação direta do logging.Filter em um StreamHandler real
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.addFilter(SecretSanitizingFilter())

    test_logger = logging.getLogger("test_secret_sanitizer")
    test_logger.handlers = [handler]
    test_logger.setLevel(logging.INFO)
    test_logger.propagate = False

    test_logger.error("Falha crítica com token %s e chave %s", fake_tg_token, fake_gemini)
    logged_output = stream.getvalue()

    assert fake_tg_token not in logged_output
    assert fake_gemini not in logged_output
    assert "[REDACTED" in logged_output
