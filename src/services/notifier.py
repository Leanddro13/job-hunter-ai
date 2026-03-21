import html
import logging
import time
from typing import Any, Dict, Optional, Union

import requests

from src.config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, sanitize_log_message
from src.models import JobOpportunity, MatchAnalysis

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 12


def format_alert_message(
    job_data: Union[JobOpportunity, Dict[str, Any]],
    ai_analysis: Union[MatchAnalysis, Dict[str, Any]],
) -> str:
    """
    Formata o alerta em HTML para envio via Telegram:

    🚨 Nova Oportunidade Encontrada!
    Tipo: [Tipo / Modelo]
    Área: [Área]
    Empresa/Órgão: [Nome]

    🎯 Match com seu Perfil: [XX]%

    🤖 Análise do Gemini: [Resumo gerado pela IA]

    🔗 Link para inscrição: [URL]
    """
    # Extração compatível com objeto Pydantic ou Dicionário
    if isinstance(job_data, dict):
        url = job_data.get("url", "").strip()
        job_company = job_data.get("company", "Não informada")
        job_type_fallback = job_data.get("job_type", "Júnior")
        work_model_fallback = job_data.get("work_model", "Remoto")
        area_fallback = job_data.get("category", "Geral")
    else:
        url = job_data.url.strip()
        job_company = job_data.company
        job_type_fallback = job_data.job_type
        work_model_fallback = job_data.work_model
        area_fallback = job_data.category

    if isinstance(ai_analysis, dict):
        match_score = ai_analysis.get("match_score", 0)
        job_type = ai_analysis.get("job_type", f"{job_type_fallback} / {work_model_fallback}")
        area = ai_analysis.get("area", area_fallback)
        company_or_org = ai_analysis.get("company_or_org", job_company)
        analysis_summary = ai_analysis.get("analysis_summary", "")
    else:
        match_score = ai_analysis.match_score
        job_type = ai_analysis.job_type
        area = ai_analysis.area
        company_or_org = ai_analysis.company_or_org
        analysis_summary = ai_analysis.analysis_summary

    # Higieniza campos de texto para formato HTML seguro
    safe_job_type = html.escape(str(job_type))
    safe_area = html.escape(str(area))
    safe_company = html.escape(str(company_or_org))
    safe_summary = html.escape(str(analysis_summary))
    safe_url = html.escape(str(url))

    template = (
        f"🚨 <b>Nova Oportunidade Encontrada!</b>\n"
        f"<b>Tipo:</b> {safe_job_type}\n"
        f"<b>Área:</b> {safe_area}\n"
        f"<b>Empresa/Órgão:</b> {safe_company}\n\n"
        f"🎯 <b>Match com seu Perfil:</b> {match_score}%\n\n"
        f"🤖 <b>Análise do Gemini:</b> {safe_summary}\n\n"
        f"🔗 <b>Link para inscrição:</b> <a href=\"{safe_url}\">{safe_url}</a>"
    )

    return template


def send_telegram_message(
    text: str,
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
    max_retries: int = 3,
) -> bool:
    """
    Envia uma mensagem de texto formatada para o chat do Telegram usando o endpoint oficial sendMessage.
    Contempla controle de rate limit (HTTP 429) e retentativas automáticas.
    """
    token = bot_token if bot_token is not None else TELEGRAM_BOT_TOKEN
    target_chat = chat_id if chat_id is not None else TELEGRAM_CHAT_ID

    if not token or not target_chat:
        logger.warning(
            "TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID não configurados. A mensagem não será enviada ao Telegram."
        )
        return False

    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": target_chat,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }

    for attempt in range(1, max_retries + 1):
        try:
            response = requests.post(api_url, json=payload, timeout=DEFAULT_TIMEOUT)

            # Sucesso
            if response.status_code == 200:
                logger.info("Mensagem enviada com sucesso ao Telegram.")
                return True

            # Rate Limit da API do Telegram (HTTP 429)
            if response.status_code == 429:
                resp_json = response.json()
                retry_after = resp_json.get("parameters", {}).get("retry_after", 3)
                logger.warning(
                    f"Rate limit do Telegram (429). Aguardando {retry_after}s antes de retentar (tentativa {attempt}/{max_retries})..."
                )
                time.sleep(retry_after)
                continue

            # Erro de formatação ou outros erros HTTP
            safe_resp = sanitize_log_message(response.text, extra_secrets=[token, target_chat])
            logger.error(f"Erro ao enviar para Telegram. Status: {response.status_code}, Resposta: {safe_resp}")
            if response.status_code >= 500:
                time.sleep(2 * attempt)
            else:
                break

        except requests.exceptions.RequestException as e:
            safe_err = sanitize_log_message(str(e), extra_secrets=[token, target_chat])
            logger.warning(f"Erro de rede ao conectar com Telegram API ({attempt}/{max_retries}): {safe_err}")
            time.sleep(2 * attempt)

    return False


def send_telegram_alert(
    job_data: Union[JobOpportunity, Dict[str, Any]],
    ai_analysis: Union[MatchAnalysis, Dict[str, Any]],
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
) -> bool:
    """
    Formata e dispara o alerta oficial de uma vaga aprovada para o canal/chat configurado.
    """
    message_text = format_alert_message(job_data, ai_analysis)
    return send_telegram_message(message_text, bot_token=bot_token, chat_id=chat_id)


def send_test_message(bot_token: Optional[str] = None, chat_id: Optional[str] = None) -> bool:
    """
    Envia uma mensagem de teste simples ('Olá, mundo!') para validar a comunicação e credenciais do bot.
    """
    test_text = (
        "🤖 <b>Job Hunter AI: Teste de Comunicação</b>\n\n"
        "✅ O bot do Telegram foi conectado e autenticado com sucesso!\n"
        "Você começará a receber alertas de oportunidades de Cibersegurança e Web3 aqui."
    )
    return send_telegram_message(test_text, bot_token=bot_token, chat_id=chat_id)

