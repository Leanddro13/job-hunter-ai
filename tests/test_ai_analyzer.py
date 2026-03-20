import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.models import JobOpportunity, MatchAnalysis
from src.services.ai_analyzer import (
    GeminiAnalyzer,
    build_evaluation_prompt,
    load_curriculo,
    mock_analyze_job,
)


def test_load_curriculo():
    curriculo = load_curriculo()
    assert len(curriculo) > 50
    assert "Candidato" in curriculo or "Currículo" in curriculo
    assert "Cibersegurança" in curriculo
    assert "Blockchain" in curriculo
    print("✓ test_load_curriculo passed")


def test_build_evaluation_prompt():
    job = JobOpportunity(
        title="Estágio em Cibersegurança / Pentest",
        company="SecDev Ltda",
        category="Cybersecurity",
        job_type="Estágio",
        work_model="Remoto",
        description="Apoio na realização de testes de intrusão, relatórios OWASP e testes em Python.",
        url="https://secdev.com/vagas/1",
        source="Teste",
    )
    curriculo = "Currículo de teste com conhecimentos em Python e Kali Linux."
    prompt = build_evaluation_prompt(job, curriculo)

    assert "Estágio em Cibersegurança" in prompt
    assert "SecDev Ltda" in prompt
    assert "OWASP" in prompt
    assert "Kali Linux" in prompt
    print("✓ test_build_evaluation_prompt passed")


def test_schema_validation():
    # Schema válido
    valid = MatchAnalysis(
        match_score=85,
        job_type="Estágio / Remoto",
        area="Cibersegurança",
        company_or_org="SecDev",
        analysis_summary="Ótima compatibilidade com base em Python e ferramentas de pentest.",
        is_approved=True,
    )
    assert valid.match_score == 85
    assert valid.is_approved is True

    # Teste de pontuação limite
    try:
        MatchAnalysis(
            match_score=150,  # Inválido (> 100)
            job_type="Júnior",
            area="Cyber",
            company_or_org="Org",
            analysis_summary="Resumo",
            is_approved=True,
        )
        assert False, "Deveria ter falhado para score > 100"
    except Exception:
        pass

    print("✓ test_schema_validation passed")


def test_mock_analyzer_logic():
    curriculo = load_curriculo()

    # Vaga de estágio positiva
    good_job = JobOpportunity(
        title="Estágio em Cibersegurança e SOC",
        company="CyberTech",
        category="Cybersecurity",
        job_type="Estágio",
        work_model="Remoto",
        description="Monitoramento de eventos de segurança, suporte a incidentes e automação com Python.",
        url="https://example.com/good",
    )
    analysis_good = mock_analyze_job(good_job, curriculo)
    assert analysis_good.match_score >= 60
    assert analysis_good.is_approved is True

    # Vaga com requisito sênior explícito
    senior_job = JobOpportunity(
        title="Senior Security Architect",
        company="BigCorp",
        category="Cybersecurity",
        job_type="Júnior",
        work_model="Remoto",
        description="Necessário mínimo de 5+ anos de experiência liderando arquitetura de segurança cloud.",
        url="https://example.com/senior",
    )
    analysis_senior = mock_analyze_job(senior_job, curriculo)
    assert analysis_senior.match_score < 60
    assert analysis_senior.is_approved is False
    print("✓ test_mock_analyzer_logic passed")


def test_rate_limit_behavior():
    # Testa se o rate limiter respeita o intervalo
    analyzer = GeminiAnalyzer(api_key=None, rate_limit_seconds=0.2)
    start = time.time()
    analyzer._enforce_rate_limit()
    analyzer._enforce_rate_limit()
    elapsed = time.time() - start
    assert elapsed >= 0.19
    print("✓ test_rate_limit_behavior passed")


def test_batch_analyze():
    analyzer = GeminiAnalyzer(api_key=None)
    jobs = [
        JobOpportunity(
            title="Estágio em Pentest",
            company="Empresa A",
            category="Cybersecurity",
            job_type="Estágio",
            url="https://example.com/1",
        ),
        JobOpportunity(
            title="Desenvolvedor Solidity Júnior",
            company="DAO B",
            category="Web3",
            job_type="Júnior",
            url="https://example.com/2",
        ),
    ]
    results = analyzer.batch_analyze(jobs)
    assert len(results) == 2
    for job, analysis in results:
        assert isinstance(analysis, MatchAnalysis)
        print(f"Resultado batch para '{job.title}': {analysis.match_score}% - Aprovado: {analysis.is_approved}")
    print("✓ test_batch_analyze passed")


if __name__ == "__main__":
    test_load_curriculo()
    test_build_evaluation_prompt()
    test_schema_validation()
    test_mock_analyzer_logic()
    test_rate_limit_behavior()
    test_batch_analyze()
    print("\nTodos os testes do Analisador de IA (Gemini) passaram com sucesso!")

