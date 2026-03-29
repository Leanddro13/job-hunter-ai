import logging
import re
import time
from pathlib import Path
from typing import Any, List, Optional, Tuple

from google import genai
from google.genai import types

from src.config import CURRICULO_PATH, GEMINI_API_KEY, GEMINI_MODEL
from src.models import (
     JobOpportunity,
    MatchAnalysis,
    _parse_locations_from_fragment,
    parse_dirty_llm_json,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """Você é um Recrutador Técnico Sênior e Especialista em Avaliação de Talentos nas áreas de Cibersegurança (SOC, Pentest, AppSec, DevSecOps, GRC, Red/Blue Team), Blockchain/Web3 (Smart Contracts, Solidity, Rust, EVM, DAOs, Bounties) e Bolsas de Pesquisa/Fomento (PIBIC, CNPq, FAPESP).

Sua missão é avaliar com rigor técnico a compatibilidade entre a OPORTUNIDADE (vaga, bolsa ou bounty) e o CURRÍCULO do candidato.

DIRETRIZES FUNDAMENTAIS:
1. PÚBLICO-ALVO: O candidato é focado em posições de entrada: Estágio, Júnior, Trainee, Bolsas de Pesquisa/Fomento ou Bounties/Freelance em Web3/Cyber.
2. PENALIZAÇÃO DE SÊNIOR/PLENO DISFARÇADO:
   - Se a vaga se intitula "Júnior" ou "Estágio", mas na descrição exige 2+ anos de experiência profissional formal, liderança técnica ou arquitetura de sistemas corporativos em larga escala, considere como Sênior/Pleno disfarçado.
   - Atribua match_score < 50 e marque is_approved = False.
3. MODALIDADE E RESTRIÇÕES GEOGRÁFICAS ("FALSO REMOTO"):
   - Verifique o modelo de trabalho preferido e a localização do candidato no currículo.
   - Se o candidato aceitar apenas trabalho Remoto, reprove vagas Híbridas ou Presenciais (match_score <= 45, is_approved = False).
   - Atenção a restrições geográficas ocultas em vagas remotas (ex: "Remoto apenas para residentes em SP", "Exclusivo moradores do RJ", "Remote - US Only"). Se a localidade do candidato no currículo não atender comprovadamente à exigência geográfica da vaga, reprove (match_score <= 45, is_approved = False).
4. VALORIZAÇÃO DE POTENCIAL E BASE TÉCNICA:
   - Valorize domínio de fundamentos (redes, Linux, lógica de programação), ferramentas essenciais (Wireshark, Nmap, Burp Suite, Git, Docker), linguagens (Python, Solidity, JavaScript, Rust básico) e projetos pessoais/acadêmicos descritos no currículo.
   - Para Bolsas Acadêmicas/Editais: pontue alto (match_score >= 70) se o tema envolver computação, segurança, criptografia, dados ou blockchain.
   - Para Bounties Web3: pontue alto (match_score >= 65) se for uma tarefa que o candidato tem capacidade técnica de pesquisar e executar (auditorias, smart contracts, bugs).
5. CRITÉRIOS DE APROVAÇÃO (is_approved):
   - Deve ser True APENAS se match_score >= 60 E a oportunidade for genuinamente compatível com o nível, modalidade e localização do candidato.
6. RESUMO (analysis_summary):
   - Escreva um resumo conciso de 2 a 3 linhas em português (Brasil), destacando exatamente por que a vaga tem (ou não tem) match com o currículo e os pontos de atenção.

Responda OBRIGATORIAMENTE no formato JSON estrito conforme o schema fornecido.
"""

FOREIGN_COUNTRY_CODES = {"US", "EU", "UK", "CA"}


def load_curriculo(curriculo_path: Path = CURRICULO_PATH) -> str:
    """Carrega o texto do currículo do candidato em Markdown."""
    if not curriculo_path.exists():
        logger.warning(f"Arquivo de currículo não encontrado em {curriculo_path}. Usando perfil genérico.")
        return "Candidato Júnior/Estágio em Cibersegurança e Web3/Blockchain. Localização: Brasil. Python, Solidity, Pentest básico."

    try:
        with open(curriculo_path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception as e:
        logger.error(f"Erro ao ler currículo em {curriculo_path}: {e}")
        return ""


def extract_candidate_preferences(curriculo_text: str) -> dict:
    """
    Extrai do currículo em texto livre/Markdown o país, UF(s) de residência e se o candidato
    exige exclusivamente vagas remotas.
    """
    country = "BR"
    states: list[str] = []
    remote_only = False

    if not curriculo_text:
        return {"country": country, "states": states, "remote_only": remote_only}

    text_lower = curriculo_text.lower()

    # Detecta preferência exclusiva por trabalho remoto
    if re.search(
        r"(?:modelo(?:\s+de\s+trabalho)?(?:\s+preferido)?|modalidade)\s*\*{0,2}\s*:\s*\*{0,2}\s*(?:apenas|somente|exclusivamente|100%)\s+remoto",
        text_lower,
    ) or re.search(r"\b(?:apenas|somente|exclusivamente)\s+(?:vagas?\s+)?remot[oa]s?\b", text_lower):
        remote_only = True

    # Extrai linhas que declaram localização/residência do candidato
    location_patterns = [
        r"(?:localiza[çc][ãa]o(?:\s*/\s*fuso)?|cidade(?:\s*/\s*estado)?|resid[êe]ncia|estado)\s*\*{0,2}\s*:\s*\*{0,2}\s*([^\n]+)",
        r"\b(?:residente|morador|moro|localizado)\s+(?:em|no|na)\s+([^\n.;]+)",
    ]
    for pat in location_patterns:
        for match in re.finditer(pat, curriculo_text, flags=re.IGNORECASE):
            frag = match.group(1)
            if re.search(r"\b(?:usa|united\s+states|estados\s+unidos)\b", frag, re.IGNORECASE):
                country = "US"
            for uf in _parse_locations_from_fragment(frag):
                if uf not in states:
                    states.append(uf)

    return {"country": country, "states": states, "remote_only": remote_only}


def check_eligibility_constraints(job: JobOpportunity, curriculo_text: str) -> Tuple[bool, str]:
    """
    Verifica regras determinísticas de negócio (modalidade Remota/Híbrida/Presencial e
    restrições geográficas como 'remoto apenas para residentes em SP' ou 'US Only').
    Retorna (is_compatible, rejection_reason).
    """
    prefs = extract_candidate_preferences(curriculo_text)

    # 1. Regra de modalidade (ex: candidato quer apenas remoto, mas vaga é híbrida ou presencial)
    if prefs["remote_only"] and job.work_model in ("Híbrido", "Presencial"):
        return (
            False,
            f"Incompatibilidade de modalidade: vaga exige trabalho {job.work_model}, mas o perfil aceita apenas Remoto.",
        )

    # 2. Regra de restrição geográfica
    if job.location_restriction:
        required_locs = [loc.strip().upper() for loc in job.location_restriction.split(",") if loc.strip()]

        # Restrição internacional (ex: US Only, EU Only) vs candidato no Brasil
        foreign_reqs = [loc for loc in required_locs if loc in FOREIGN_COUNTRY_CODES]
        if foreign_reqs and prefs["country"] not in foreign_reqs:
            return (
                False,
                f"Restrição geográfica incompatível: vaga exclusiva para residentes em {', '.join(foreign_reqs)}.",
            )

        # Restrição estadual brasileira (ex: 'Remoto apenas para residentes em SP' ou 'Híbrido - SP')
        br_reqs = [loc for loc in required_locs if loc not in FOREIGN_COUNTRY_CODES]
        if br_reqs:
            candidate_states = prefs["states"]
            if not candidate_states or not any(uf in br_reqs for uf in candidate_states):
                cand_desc = ", ".join(candidate_states) if candidate_states else "estado não confirmado no currículo"
                return (
                    False,
                    f"Restrição geográfica incompatível: vaga restrita a {', '.join(br_reqs)} ({cand_desc}).",
                )

    return True, ""


def build_evaluation_prompt(job: JobOpportunity, curriculo_text: str) -> str:
    """Monta o prompt para envio ao modelo Gemini."""
    restriction_label = job.location_restriction if job.location_restriction else "Nenhuma (Irrestrito)"
    return f"""
Avalie a oportunidade abaixo em relação ao currículo do candidato:

=== CURRÍCULO DO CANDIDATO ===
{curriculo_text}

=== DETALHES DA OPORTUNIDADE ===
Título: {job.title}
Empresa / Órgão: {job.company}
Categoria: {job.category}
Tipo Declarado: {job.job_type}
Modelo de Trabalho: {job.work_model}
Restrição Geográfica Detectada: {restriction_label}
Origem: {job.source}
Link: {job.url}
Descrição:
{job.description if job.description else "Descrição detalhada disponível no link da vaga."}
"""


def mock_analyze_job(job: JobOpportunity, curriculo_text: str) -> MatchAnalysis:
    """
    Análise simulada baseada em heurísticas e regras de negócio (nível, modalidade e localização)
    para testes offline ou quando a chave da API não estiver disponível.
    """
    title_lower = job.title.lower()
    desc_lower = job.description.lower()
    combined = f"{title_lower} {desc_lower}"

    # Verifica restrições determinísticas de modalidade e geografia
    is_eligible, rejection_reason = check_eligibility_constraints(job, curriculo_text)
    if not is_eligible:
        return MatchAnalysis(
            match_score=35,
            job_type=f"{job.job_type} / {job.work_model}",
            area=job.category,
            company_or_org=job.company,
            analysis_summary=f"Não recomendada (35%): {rejection_reason}",
            is_approved=False,
        )

    # Pontuação base
    score = 50
    if job.category in ["Web3", "Cybersecurity", "Bolsa"]:
        score += 15

    if any(k in combined for k in ["estágio", "estagio", "intern", "junior", "júnior", "bounty", "bolsa"]):
        score += 15

    if any(k in combined for k in ["python", "solidity", "pentest", "soc", "smart contract", "segurança"]):
        score += 10

    # Penalização de seniores
    if any(k in combined for k in ["senior", "sênior", "pleno", "lead", "staff", "3+ anos", "5+ anos"]):
        score = min(score, 40)

    score = max(0, min(100, score))
    is_approved = score >= 60

    summary = (
        f"Compatibilidade heurística ({score}%): Vaga alinhada com as áreas de interesse ({job.category}). "
        f"Requisitos de nível e localização compatíveis com o perfil."
        if is_approved
        else f"Não recomendada ({score}%): Exige perfil mais avançado ou requisitos desalinhados."
    )

    return MatchAnalysis(
        match_score=score,
        job_type=f"{job.job_type} / {job.work_model}",
        area=job.category,
        company_or_org=job.company,
        analysis_summary=summary,
        is_approved=is_approved,
    )


_UNSET = object()


class GeminiAnalyzer:
    """
    Gerenciador da análise de compatibilidade via Google Gemini API,
    com Structured Outputs, validação Pydantic + Regex, controle de Rate Limit (15 RPM)
    e retentativas exponenciais.
    """

    FALLBACK_MODELS = (
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3-flash",
        "gemini-2.5-flash",
    )

    def __init__(
        self,
        api_key: Any = _UNSET,
        model_name: str = GEMINI_MODEL,
        rate_limit_seconds: float = 4.0,
    ):
        if api_key is _UNSET:
            self.api_key = GEMINI_API_KEY
        else:
            self.api_key = api_key or ""
        self.model_name = model_name
        self.rate_limit_seconds = rate_limit_seconds
        self.last_call_time = 0.0

        if self.api_key:
            self.client = genai.Client(api_key=self.api_key)
        else:
            self.client = None
            logger.warning("GEMINI_API_KEY não configurada (ou modo mock ativo). Operando em modo simulado.")

    def _enforce_rate_limit(self) -> None:
        """Garante intervalo mínimo entre chamadas para respeitar o limite gratuito (15 RPM)."""
        now = time.time()
        elapsed = now - self.last_call_time
        if elapsed < self.rate_limit_seconds:
            wait_time = self.rate_limit_seconds - elapsed
            logger.debug(f"Aguardando {wait_time:.2f}s para respeitar o Rate Limit do Gemini...")
            time.sleep(wait_time)
        self.last_call_time = time.time()

    def analyze_job(
        self,
        job: JobOpportunity,
        curriculo_text: Optional[str] = None,
        max_retries: int = 3,
    ) -> MatchAnalysis:
        """
        Analisa uma oportunidade contra o currículo do candidato utilizando Gemini e Structured Outputs.
        """
        curriculo = curriculo_text if curriculo_text is not None else load_curriculo()

        # Se não houver cliente configurado, recorre ao mock
        if not self.client:
            return mock_analyze_job(job, curriculo)

        prompt = build_evaluation_prompt(job, curriculo)
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=MatchAnalysis,
            system_instruction=SYSTEM_PROMPT,
            temperature=0.2,
        )

        for attempt in range(1, max_retries + 1):
            try:
                self._enforce_rate_limit()

                # Chamada oficial via SDK google-genai
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=config,
                )

                # Extrai objeto Pydantic do response.parsed ou higieniza response.text via Regex + Pydantic
                if hasattr(response, "parsed") and isinstance(response.parsed, MatchAnalysis):
                    analysis = response.parsed
                elif response.text:
                    analysis = parse_dirty_llm_json(response.text)
                else:
                    raise ValueError("Resposta vazia do modelo Gemini.")

                # Garantia determinística das regras de negócio (modalidade, geografia e nota mínima)
                is_eligible, rejection_reason = check_eligibility_constraints(job, curriculo)
                if not is_eligible:
                    analysis.match_score = min(analysis.match_score, 45)
                    analysis.is_approved = False
                    if rejection_reason not in analysis.analysis_summary:
                        analysis.analysis_summary = f"{rejection_reason} {analysis.analysis_summary}".strip()

                if analysis.match_score < 60:
                    analysis.is_approved = False

                logger.info(
                    f"Análise Gemini concluída para '{job.title}': "
                    f"Score {analysis.match_score}%, Aprovada: {analysis.is_approved}"
                )
                return analysis

            except Exception as e:
                err_str = str(e)
                logger.warning(f"Tentativa {attempt}/{max_retries} falhou para '{job.title}': {err_str}")

                # Se o erro for de modelo indisponível (404 / NOT_FOUND), troca automaticamente para o modelo recomendado
                if "404" in err_str or "not_found" in err_str.lower() or "not found" in err_str.lower():
                    suggested_match = re.search(r"use models/([A-Za-z0-9._-]+)", err_str)
                    if suggested_match and suggested_match.group(1) != self.model_name:
                        new_model = suggested_match.group(1)
                        logger.info(f"Atualizando modelo Gemini automaticamente para '{new_model}'...")
                        self.model_name = new_model
                        continue
                    for candidate_model in self.FALLBACK_MODELS:
                        if candidate_model != self.model_name:
                            logger.info(f"Tentando fallback de modelo para '{candidate_model}'...")
                            self.model_name = candidate_model
                            break

                # Tratamento de Rate Limit (HTTP 429 ou Resource Exhausted)
                if "429" in err_str or "exhausted" in err_str.lower():
                    sleep_backoff = 5 * attempt
                    logger.warning(f"Rate limit atingido. Pausando por {sleep_backoff}s antes de retentar...")
                    time.sleep(sleep_backoff)
                elif attempt < max_retries:
                    time.sleep(2 * attempt)
                else:
                    logger.error(f"Todas as tentativas esgotadas para '{job.title}'. Utilizando análise de contingência.")
                    return mock_analyze_job(job, curriculo)

        return mock_analyze_job(job, curriculo)

    def batch_analyze(
        self,
        jobs: List[JobOpportunity],
        curriculo_text: Optional[str] = None,
    ) -> List[Tuple[JobOpportunity, MatchAnalysis]]:
        """
        Analisa uma lista de vagas em sequência, respeitando o rate limit.
        Retorna pares (JobOpportunity, MatchAnalysis).
        """
        results: List[Tuple[JobOpportunity, MatchAnalysis]] = []
        curriculo = curriculo_text if curriculo_text is not None else load_curriculo()

        for idx, job in enumerate(jobs, start=1):
            logger.info(f"Analisando vaga {idx}/{len(jobs)}: {job.title} ({job.company})")
            analysis = self.analyze_job(job, curriculo)
            results.append((job, analysis))

        return results


# Instância global padrão
_analyzer_instance = None


def get_analyzer() -> GeminiAnalyzer:
    """Retorna a instância padrão do GeminiAnalyzer."""
    global _analyzer_instance
    if _analyzer_instance is None:
        _analyzer_instance = GeminiAnalyzer()
    return _analyzer_instance


def analyze_job(job: JobOpportunity, curriculo_text: Optional[str] = None) -> MatchAnalysis:
    """Função utilitária para análise direta de uma vaga."""
    return get_analyzer().analyze_job(job, curriculo_text)
