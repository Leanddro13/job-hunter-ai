import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Dict, List

# Adiciona o diretório raiz ao sys.path para importações absolutas
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.config import (
    CURRICULO_PATH,
    SEEN_JOBS_PATH,
    configure_secure_logging,
    validate_config,
)
from src.models import JobOpportunity
from src.scrapers.cyber_scraper import scrape_cyber_jobs
from src.scrapers.deep_search import scrape_deep_search_jobs
from src.scrapers.web3_scraper import scrape_web3_jobs
from src.services.ai_analyzer import GeminiAnalyzer, load_curriculo
from src.services.notifier import send_telegram_alert, send_test_message
from src.services.storage import JobStorage

# Configuração de logs segura com filtro de sanitização contra vazamento de secrets
configure_secure_logging(level=logging.INFO)
logger = logging.getLogger("job_hunter")


def run_pipeline(dry_run: bool = False, use_mock_ai: bool = False) -> Dict[str, int]:
    """
    Executa o fluxo completo do Job Hunter AI:
    1. Carrega currículo e histórico de vagas vistas.
    2. Executa os 3 coletores (Web3, Cyber, Deep Search).
    3. Filtra vagas inéditas.
    4. Analisa compatibilidade via Gemini (ou mock para testes).
    5. Dispara alerta via Telegram para vagas aprovadas (match >= 60%).
    6. Atualiza e salva o histórico anti-duplicidade em seen_jobs.json.
    """
    logger.info("=" * 65)
    logger.info("🚀 INICIANDO EXECUÇÃO DO JOB HUNTER AI")
    logger.info("=" * 65)

    stats = {
        "total_collected": 0,
        "new_jobs": 0,
        "analyzed": 0,
        "approved": 0,
        "alerts_sent": 0,
    }

    # 1. Carrega currículo e histórico de vagas
    logger.info("Passo 1/6: Carregando currículo e controle de estado...")
    curriculo_text = load_curriculo(CURRICULO_PATH)
    if not curriculo_text:
        logger.error("Currículo vazio ou não encontrado. Abortando execução.")
        return stats

    storage = JobStorage(file_path=SEEN_JOBS_PATH)
    logger.info(
        f"Histórico carregado: {len(storage.seen_jobs)} vagas registradas em {SEEN_JOBS_PATH.name}."
    )

    # 2. Executa os coletores
    logger.info("Passo 2/6: Executando coletores de vagas...")
    raw_jobs: List[JobOpportunity] = []

    try:
        web3_jobs = scrape_web3_jobs()
        raw_jobs.extend(web3_jobs)
        logger.info(f"-> Web3 / DAOs / Bounties: {len(web3_jobs)} oportunidades.")
    except Exception as e:
        logger.error(f"Falha não tratada no coletor Web3: {e}")

    try:
        cyber_jobs = scrape_cyber_jobs()
        raw_jobs.extend(cyber_jobs)
        logger.info(f"-> Cibersegurança / Tech BR: {len(cyber_jobs)} oportunidades.")
    except Exception as e:
        logger.error(f"Falha não tratada no coletor Cyber: {e}")

    try:
        deep_search_jobs = scrape_deep_search_jobs()
        raw_jobs.extend(deep_search_jobs)
        logger.info(f"-> Deep Search (Bolsas/Gupy/LinkedIn): {len(deep_search_jobs)} oportunidades.")
    except Exception as e:
        logger.error(f"Falha não tratada no Deep Search: {e}")

    stats["total_collected"] = len(raw_jobs)
    logger.info(f"Total bruto de vagas coletadas: {stats['total_collected']}")

    # 3. Filtra apenas vagas inéditas
    logger.info("Passo 3/6: Filtrando oportunidades inéditas...")
    unique_new_jobs: List[JobOpportunity] = []
    seen_in_this_run = set()

    for job in raw_jobs:
        if not job.id or job.id in seen_in_this_run:
            continue
        seen_in_this_run.add(job.id)

        if not storage.is_job_seen(job.id):
            unique_new_jobs.append(job)

    stats["new_jobs"] = len(unique_new_jobs)
    logger.info(
        f"Vagas inéditas para análise: {stats['new_jobs']} (descartadas {len(raw_jobs) - stats['new_jobs']} já vistas/duplicadas)."
    )

    if not unique_new_jobs:
        logger.info("Nenhuma nova vaga inédita encontrada nesta execução.")
        logger.info("=" * 65)
        logger.info("🏁 EXECUÇÃO CONCLUÍDA")
        logger.info("=" * 65)
        return stats

    # 4. Inicializa o Analisador de IA
    logger.info("Passo 4/6: Inicializando cérebro de IA (Google Gemini)...")
    if use_mock_ai:
        logger.info("Modo mock forçado para IA.")
        analyzer = GeminiAnalyzer(api_key=None)
    else:
        analyzer = GeminiAnalyzer()

    # 5. Analisa vagas inéditas e notifica aprovadas
    logger.info("Passo 5/6: Avaliando compatibilidade das vagas inéditas...")
    try:
        for index, job in enumerate(unique_new_jobs, start=1):
            logger.info(
                f"[{index}/{len(unique_new_jobs)}] Avaliando: '{job.title}' | {job.company} ({job.category})"
            )

            try:
                analysis = analyzer.analyze_job(job, curriculo_text)
                stats["analyzed"] += 1

                logger.info(
                    f"   ↳ Score: {analysis.match_score}% | Aprovada: {analysis.is_approved}"
                )

                # Notifica no Telegram se aprovada (match_score >= 60)
                if analysis.is_approved:
                    stats["approved"] += 1
                    logger.info("   🎉 VAGA APROVADA! Disparando alerta no Telegram...")

                    if not dry_run:
                        alert_sent = send_telegram_alert(job, analysis)
                        if alert_sent:
                            stats["alerts_sent"] += 1
                            logger.info("   ✅ Alerta enviado com sucesso ao Telegram.")
                        else:
                            logger.warning("   ⚠️ Falha ao entregar alerta no Telegram.")
                    else:
                        logger.info("   [DRY-RUN] Notificação simulada (não disparada).")

                # 6. Registra a vaga como vista (independente de aprovada ou reprovada)
                if not dry_run:
                    storage.mark_job_as_seen(job.id)

            except Exception as e:
                logger.error(f"Erro ao processar vaga '{job.title}': {e}")
                # Em caso de erro, marca para evitar loop infinito em execuções futuras
                if not dry_run:
                    storage.mark_job_as_seen(job.id)
    except KeyboardInterrupt:
        logger.warning("Execução interrompida manualmente (Ctrl+C). Salvando progresso parcial...")
    finally:
        # 7. Salva o arquivo de controle visto atualizado (mesmo se interrompido por Ctrl+C)
        if not dry_run:
            logger.info("Passo 6/6: Salvando estado persistente (seen_jobs.json)...")
            storage.save()
        else:
            logger.info("Passo 6/6: [DRY-RUN] Alterações no seen_jobs.json descartadas.")

    # Resumo final
    logger.info("=" * 65)
    logger.info("📊 RESUMO DA EXECUÇÃO:")
    logger.info(f" - Total de vagas coletadas: {stats['total_collected']}")
    logger.info(f" - Oportunidades inéditas analisadas: {stats['analyzed']}")
    logger.info(f" - Oportunidades aprovadas (>= 60%): {stats['approved']}")
    logger.info(f" - Alertas enviados ao Telegram: {stats['alerts_sent']}")
    logger.info(f" - Histórico total registrado: {len(storage.seen_jobs)} vagas")
    logger.info("=" * 65)

    return stats


def main():
    """Ponto de entrada via linha de comando."""
    parser = argparse.ArgumentParser(description="Job Hunter AI - Pipeline Principal")
    parser.add_argument(
        "--test-telegram",
        action="store_true",
        help="Envia uma mensagem de teste no Telegram para validar as credenciais e sai.",
    )
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="Verifica as variáveis de ambiente necessárias e exibe status.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa os coletores e IA sem persistir seen_jobs.json e sem enviar mensagens reais.",
    )
    parser.add_argument(
        "--mock-ai",
        action="store_true",
        help="Usa heurísticas locais de IA em vez de consumir a API do Gemini.",
    )

    args = parser.parse_args()

    if args.check_config:
        status = validate_config()
        print("\n📋 Status das Variáveis de Ambiente:")
        for k, v in status.items():
            print(f" - {k}: {'✅ Configurado' if v else '❌ Não configurado'}")
        return

    if args.test_telegram:
        logger.info("Enviando mensagem de teste ao Telegram...")
        success = send_test_message()
        if success:
            print("\n✅ Mensagem de teste enviada com sucesso ao seu Telegram!")
        else:
            print("\n❌ Falha ao enviar mensagem de teste. Verifique TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID.")
        return

    run_pipeline(dry_run=args.dry_run, use_mock_ai=args.mock_ai)


if __name__ == "__main__":
    main()

