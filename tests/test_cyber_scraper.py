import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.models import JobOpportunity
from src.scrapers.cyber_scraper import (
    clean_html_text,
    detect_job_type,
    detect_work_model,
    extract_company_from_title,
    is_negative_title,
    matches_cyber_keywords,
    scrape_cyber_jobs,
)


def test_cyber_filters():
    # Palavras-chave negativas no título
    assert is_negative_title("Senior Security Analyst") is True
    assert is_negative_title("Staff AppSec Engineer") is True
    assert is_negative_title("Lead Pentester") is True
    assert is_negative_title("Analista de Segurança da Informação Pleno") is True
    assert is_negative_title("Especialista em Cibersegurança") is True

    # Aceita Júnior, Estágio e cargos não-seniores
    assert is_negative_title("Junior Security Analyst") is False
    assert is_negative_title("Estágio em Cibersegurança") is False
    assert is_negative_title("SOC Analyst Tier 1") is False
    assert is_negative_title("DevSecOps Intern") is False
    print("✓ test_cyber_filters passed")


def test_matches_cyber_keywords():
    assert matches_cyber_keywords("SOC Analyst Tier 1") is True
    assert matches_cyber_keywords("Junior Pentester (Red Team)") is True
    assert matches_cyber_keywords("Vulnerability Management Assistant") is True
    assert matches_cyber_keywords("DevSecOps Specialist") is True

    # Não deve dar falso positivo para palavras com 'soc' interno (ex: Associate)
    assert matches_cyber_keywords("Customer Success Associate") is False
    print("✓ test_matches_cyber_keywords passed")


def test_helpers():
    assert detect_work_model("[Remoto] Analista SOC") == "Remoto"
    assert detect_work_model("[Híbrido - SP] Pentester") == "Híbrido"
    assert detect_work_model("[Presencial - DF] Analista SI") == "Presencial"

    assert detect_job_type("Estágio em AppSec") == "Estágio"
    assert detect_job_type("Analista de Segurança Jr") == "Júnior"
    assert detect_job_type("Bolsa de Fomento Ciber") == "Bolsa"

    # Extração de empresa
    assert extract_company_from_title("[Remoto] DevSecOps Júnior na HackerCorp") == "HackerCorp"
    assert extract_company_from_title("[Remoto] Analista de Segurança - CyberSafe") == "CyberSafe"
    print("✓ test_helpers passed")


@pytest.mark.live
def test_live_cyber_scrape():
    print("\nExecutando coleta real de Cibersegurança...")
    jobs = scrape_cyber_jobs()
    print(f"Total de vagas de Cibersegurança retornadas: {len(jobs)}")

    if jobs:
        sample = jobs[0]
        print(f"\nExemplo coletado:")
        print(f"- Título: {sample.title}")
        print(f"- Empresa: {sample.company}")
        print(f"- Categoria: {sample.category}")
        print(f"- Tipo: {sample.job_type}")
        print(f"- Modelo: {sample.work_model}")
        print(f"- Origem: {sample.source}")
        print(f"- Link: {sample.url}")
        print(f"- ID: {sample.id}")

        assert isinstance(sample, JobOpportunity)
        assert sample.id != ""
        assert sample.title != ""
        assert sample.url.startswith("http")
        assert sample.category == "Cybersecurity"
    print("✓ test_live_cyber_scrape passed")


if __name__ == "__main__":
    test_cyber_filters()
    test_matches_cyber_keywords()
    test_helpers()
    test_live_cyber_scrape()
    print("\nTodos os testes do coletor de Cibersegurança passaram com sucesso!")

