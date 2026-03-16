import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.models import JobOpportunity
from src.scrapers.deep_search import (
    classify_category,
    classify_job_type,
    detect_work_model,
    extract_company_from_result,
    is_job_search_index,
    is_negative_title,
    scrape_deep_search_jobs,
)


def test_deep_search_helpers():
    # Valida detecção de páginas genéricas vs páginas de vagas reais
    assert is_job_search_index("https://portal.gupy.io/job-search/term=ciberseguran%C3%A7a") is True
    assert is_job_search_index("https://gupy.io/") is True
    assert is_job_search_index("https://linkedin.com/jobs/search?keywords=cyber") is True
    assert is_job_search_index("https://sidi.gupy.io/jobs/12454035?jobBoardSource=gupy") is False
    assert is_job_search_index("https://www.fapesp.br/oportunidades/7104") is False

    # Filtro negativo de títulos
    assert is_negative_title("Senior Pentester") is True
    assert is_negative_title("Analista de Segurança da Informação Pleno") is True
    assert is_negative_title("Estágio em Cibersegurança") is False
    assert is_negative_title("Bolsa de P&D em Cibersegurança") is False

    # Extração de instituição / empresa
    assert extract_company_from_result("Bolsa FAPESP", "https://fapesp.br/oportunidades/123") == "FAPESP"
    assert extract_company_from_result("Consulta de Bolsa", "http://plsql1.cnpq.br/solic/cons") == "CNPq"
    assert extract_company_from_result("Estágio em TI", "https://sidi.gupy.io/jobs/456") == "Sidi"

    # Classificações
    assert classify_category("Bolsa FAPESP de P&D", "Edital de fomento", "https://fapesp.br") == "Bolsa"
    assert classify_category("Desenvolvedor Solidity Junior", "Smart contracts", "https://gupy.io") == "Web3"
    assert classify_job_type("Estágio em SOC", "Monitoramento de segurança", "Cybersecurity") == "Estágio"
    print("✓ test_deep_search_helpers passed")


@pytest.mark.live
def test_live_deep_search():
    print("\nExecutando Deep Search real...")
    results = scrape_deep_search_jobs()
    print(f"Total de oportunidades encontradas via Deep Search: {len(results)}")

    if results:
        sample = results[0]
        print("\nExemplo coletado:")
        print(f"- Título: {sample.title}")
        print(f"- Empresa/Órgão: {sample.company}")
        print(f"- Categoria: {sample.category}")
        print(f"- Tipo: {sample.job_type}")
        print(f"- Origem: {sample.source}")
        print(f"- URL: {sample.url}")
        print(f"- ID: {sample.id}")

        assert isinstance(sample, JobOpportunity)
        assert sample.id != ""
        assert sample.title != ""
        assert sample.url.startswith("http")
    print("✓ test_live_deep_search passed")


if __name__ == "__main__":
    test_deep_search_helpers()
    test_live_deep_search()
    print("\nTodos os testes do motor de Deep Search passaram com sucesso!")

