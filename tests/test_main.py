import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.main import run_pipeline
from src.models import JobOpportunity, MatchAnalysis
from src.services.storage import JobStorage


def test_pipeline_dry_run_with_mock_scrapers():
    # Testa a lógica de ponta a ponta com scrapers mockados e mock de IA
    mock_jobs = [
        JobOpportunity(
            title="Estágio em Cibersegurança",
            company="Empresa Segura",
            category="Cybersecurity",
            job_type="Estágio",
            url="https://empresa.com/vaga1",
        ),
        JobOpportunity(
            title="Desenvolvedor Rust Web3 Júnior",
            company="Protocol DAO",
            category="Web3",
            job_type="Júnior",
            url="https://protocol.org/vaga2",
        ),
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_storage_path = Path(tmpdir) / "test_seen_jobs.json"

        with patch("src.main.SEEN_JOBS_PATH", tmp_storage_path), \
             patch("src.main.scrape_web3_jobs", return_value=[mock_jobs[1]]), \
             patch("src.main.scrape_cyber_jobs", return_value=[mock_jobs[0]]), \
             patch("src.main.scrape_deep_search_jobs", return_value=[]), \
             patch("src.main.send_telegram_alert", return_value=True) as mock_alert:

            # 1ª Execução: Vagas inéditas devem ser processadas
            stats_1 = run_pipeline(dry_run=False, use_mock_ai=True)

            assert stats_1["total_collected"] == 2
            assert stats_1["new_jobs"] == 2
            assert stats_1["analyzed"] == 2
            assert stats_1["approved"] == 2
            assert stats_1["alerts_sent"] == 2
            assert mock_alert.call_count == 2
            assert tmp_storage_path.exists()

            # 2ª Execução com os mesmos dados: nenhuma vaga deve ser analisada novamente
            mock_alert.reset_mock()
            stats_2 = run_pipeline(dry_run=False, use_mock_ai=True)

            assert stats_2["total_collected"] == 2
            assert stats_2["new_jobs"] == 0
            assert stats_2["analyzed"] == 0
            assert stats_2["approved"] == 0
            assert stats_2["alerts_sent"] == 0
            assert mock_alert.call_count == 0

    print("✓ test_pipeline_dry_run_with_mock_scrapers passed")


if __name__ == "__main__":
    test_pipeline_dry_run_with_mock_scrapers()
    print("\nTodos os testes do pipeline principal passaram com sucesso!")

