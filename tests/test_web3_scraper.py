import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.models import JobOpportunity
from src.scrapers.web3_scraper import (
    clean_html_text,
    detect_job_type,
    detect_work_model,
    matches_web3_filter,
    scrape_web3_jobs,
)


def test_clean_html_text():
    html_sample = "<p>Looking for a <b>Solidity</b> developer &amp; researcher.</p>"
    cleaned = clean_html_text(html_sample)
    assert "<b>" not in cleaned
    assert "Solidity developer & researcher." in cleaned
    print("✓ test_clean_html_text passed")


def test_filter_keywords():
    # Deve rejeitar seniores
    assert matches_web3_filter("Senior Solidity Engineer") is False
    assert matches_web3_filter("Staff Blockchain Architect") is False
    assert matches_web3_filter("Lead Smart Contract Auditor") is False
    assert matches_web3_filter("Director of Web3 Security") is False
    assert matches_web3_filter("Engenheiro de Software Pleno") is False

    # Deve aceitar termos positivos
    assert matches_web3_filter("Junior Blockchain Developer") is True
    assert matches_web3_filter("Smart Contract Security Intern") is True
    assert matches_web3_filter("Rust Protocol Bounty Contributor") is True
    assert matches_web3_filter("Web3 Security Researcher", allow_all_levels=False) is True
    assert matches_web3_filter("Developer", "Experience with Solidity and EVM") is True
    print("✓ test_filter_keywords passed")


def test_classifications():
    assert detect_work_model("Full remote worldwide") == "Remoto"
    assert detect_work_model("Trabalho Híbrido em SP") == "Híbrido"
    assert detect_work_model("Presencial em Florianópolis") == "Presencial"

    assert detect_job_type("Solidity Intern") == "Estágio"
    assert detect_job_type("Security Audit Bounty") == "Bounty"
    assert detect_job_type("Bolsa de Fomento Web3") == "Bolsa"
    assert detect_job_type("Junior Smart Contract Dev") == "Júnior"
    print("✓ test_classifications passed")


@pytest.mark.live
def test_live_scrape():
    print("\nExecutando coleta real de Web3...")
    jobs = scrape_web3_jobs()
    print(f"Total de vagas retornadas: {len(jobs)}")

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
        assert sample.category == "Web3"
    print("✓ test_live_scrape passed")


if __name__ == "__main__":
    test_clean_html_text()
    test_filter_keywords()
    test_classifications()
    test_live_scrape()
    print("\nTodos os testes do coletor Web3 passaram com sucesso!")

