import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.models import JobOpportunity, MatchAnalysis
from src.services.notifier import (
    format_alert_message,
    send_telegram_alert,
    send_telegram_message,
    send_test_message,
)


def test_format_alert_message_with_models():
    job = JobOpportunity(
        title="Estágio em Cibersegurança & SOC",
        company="CyberSafe Brasil",
        category="Cybersecurity",
        job_type="Estágio",
        work_model="Remoto",
        url="https://cybersafe.com.br/vagas/101",
    )
    analysis = MatchAnalysis(
        match_score=85,
        job_type="Estágio / Remoto",
        area="Cibersegurança",
        company_or_org="CyberSafe Brasil",
        analysis_summary="Forte aderência com a formação e conhecimentos em redes e Linux.",
        is_approved=True,
    )

    msg = format_alert_message(job, analysis)

    assert "🚨 <b>Nova Oportunidade Encontrada!</b>" in msg
    assert "<b>Tipo:</b> Estágio / Remoto" in msg
    assert "<b>Área:</b> Cibersegurança" in msg
    assert "<b>Empresa/Órgão:</b> CyberSafe Brasil" in msg
    assert "🎯 <b>Match com seu Perfil:</b> 85%" in msg
    assert "🤖 <b>Análise do Gemini:</b> Forte aderência" in msg
    assert '🔗 <b>Link para inscrição:</b> <a href="https://cybersafe.com.br/vagas/101">https://cybersafe.com.br/vagas/101</a>' in msg
    print("✓ test_format_alert_message_with_models passed")


def test_format_alert_message_html_escaping():
    # Testa caracteres especiais como < e > e & no texto
    job_dict = {
        "url": "https://example.com/apply?id=1&ref=bot",
        "company": "Tech & Sons <Ltda>",
        "job_type": "Júnior",
        "work_model": "Remoto",
        "category": "Web3",
    }
    analysis_dict = {
        "match_score": 70,
        "job_type": "Júnior / Remoto",
        "area": "Blockchain / Web3",
        "company_or_org": "Tech & Sons <Ltda>",
        "analysis_summary": "Requer conhecimentos em C++ e Solidity -> perfil aderente.",
        "is_approved": True,
    }

    msg = format_alert_message(job_dict, analysis_dict)

    # Não deve ter tags <Ltda> soltas no HTML
    assert "&lt;Ltda&gt;" in msg
    assert "Tech &amp; Sons" in msg
    assert "https://example.com/apply?id=1&amp;ref=bot" in msg
    print("✓ test_format_alert_message_html_escaping passed")


def test_unconfigured_credentials():
    # Sem credenciais, deve retornar False sem lançar exceção
    result = send_telegram_message("Teste", bot_token="", chat_id="")
    assert result is False
    print("✓ test_unconfigured_credentials passed")


def test_telegram_retry_on_429():
    with patch("requests.post") as mock_post:
        # Simula primeira resposta com 429 (rate limit) e segunda com 200 (sucesso)
        mock_resp_429 = MagicMock()
        mock_resp_429.status_code = 429
        mock_resp_429.json.return_value = {"parameters": {"retry_after": 0.05}}

        mock_resp_200 = MagicMock()
        mock_resp_200.status_code = 200

        mock_post.side_effect = [mock_resp_429, mock_resp_200]

        success = send_telegram_message(
            "Mensagem de teste com retry",
            bot_token="test_token",
            chat_id="test_chat",
            max_retries=2,
        )

        assert success is True
        assert mock_post.call_count == 2
        print("✓ test_telegram_retry_on_429 passed")


def test_send_telegram_alert_delegation():
    with patch("src.services.notifier.send_telegram_message") as mock_send:
        mock_send.return_value = True

        job = JobOpportunity(
            title="Estágio",
            company="Startup",
            category="Web3",
            url="https://test.com",
        )
        analysis = MatchAnalysis(
            match_score=90,
            job_type="Estágio",
            area="Web3",
            company_or_org="Startup",
            analysis_summary="Resumo",
            is_approved=True,
        )

        success = send_telegram_alert(job, analysis, bot_token="token", chat_id="chat")
        assert success is True
        assert mock_send.call_count == 1
        print("✓ test_send_telegram_alert_delegation passed")


if __name__ == "__main__":
    test_format_alert_message_with_models()
    test_format_alert_message_html_escaping()
    test_unconfigured_credentials()
    test_telegram_retry_on_429()
    test_send_telegram_alert_delegation()
    print("\nTodos os testes do Notificador do Telegram passaram com sucesso!")

