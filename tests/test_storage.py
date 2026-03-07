import sys
import tempfile
from pathlib import Path

# Adiciona a raiz do projeto ao sys.path para execução direta dos testes
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.services.storage import JobStorage, clean_url, generate_job_id


def test_clean_url():
    url1 = "https://example.com/jobs/123/?utm_source=linkedin&utm_medium=feed#apply"
    url2 = "https://example.com/jobs/123"
    assert clean_url(url1) == "https://example.com/jobs/123"
    assert clean_url(url2) == "https://example.com/jobs/123"
    print("✓ test_clean_url passed")


def test_generate_job_id():
    url1 = "https://web3.career/solidity-junior?utm_source=telegram"
    url2 = "https://web3.career/solidity-junior"
    assert generate_job_id(url=url1) == generate_job_id(url=url2)

    # Test fallback to Title + Company
    id_fallback = generate_job_id(url="", title="Estágio Pentest", company="CyberCorp")
    id_fallback_lower = generate_job_id(url="", title="estágio pentest ", company=" cybercorp")
    assert id_fallback == id_fallback_lower
    assert len(id_fallback) == 64  # SHA-256 hex length
    print("✓ test_generate_job_id passed")


def test_job_storage_lifecycle_and_fifo():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_file = Path(tmpdir) / "test_seen_jobs.json"
        storage = JobStorage(file_path=tmp_file, max_records=5)

        # Início: vazio
        assert storage.is_job_seen("job_1") is False

        # Marcação
        assert storage.mark_job_as_seen("job_1") is True
        assert storage.is_job_seen("job_1") is True
        # Marcação repetida retorna False
        assert storage.mark_job_as_seen("job_1") is False

        # Adiciona até exceder limite de 5
        storage.mark_job_as_seen("job_2")
        storage.mark_job_as_seen("job_3")
        storage.mark_job_as_seen("job_4")
        storage.mark_job_as_seen("job_5")
        # Neste ponto temos job_1 .. job_5
        assert len(storage.seen_jobs) == 5

        # Adiciona o 6º - job_1 deve ser descartado (FIFO)
        storage.mark_job_as_seen("job_6")
        assert len(storage.seen_jobs) == 5
        assert storage.is_job_seen("job_1") is False
        assert storage.is_job_seen("job_2") is True
        assert storage.is_job_seen("job_6") is True

        # Salva em disco
        storage.save()
        assert tmp_file.exists()

        # Recarrega em uma nova instância e valida consistência
        storage_reloaded = JobStorage(file_path=tmp_file, max_records=5)
        assert storage_reloaded.is_job_seen("job_1") is False
        assert storage_reloaded.is_job_seen("job_6") is True
        assert len(storage_reloaded.seen_jobs) == 5
        print("✓ test_job_storage_lifecycle_and_fifo passed")


if __name__ == "__main__":
    test_clean_url()
    test_generate_job_id()
    test_job_storage_lifecycle_and_fifo()
    print("\nTodos os testes de persistência passaram com sucesso!")
