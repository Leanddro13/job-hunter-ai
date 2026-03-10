import html
import json
import re
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from src.services.storage import generate_job_id

# Mapeamento de estados brasileiros (nome por extenso e capitais/polos -> UF)
BR_STATE_ALIASES: dict[str, str] = {
    "acre": "AC",
    "rio branco": "AC",
    "alagoas": "AL",
    "maceió": "AL",
    "maceio": "AL",
    "amapá": "AP",
    "amapa": "AP",
    "macapá": "AP",
    "macapa": "AP",
    "amazonas": "AM",
    "manaus": "AM",
    "bahia": "BA",
    "salvador": "BA",
    "ceará": "CE",
    "ceara": "CE",
    "fortaleza": "CE",
    "distrito federal": "DF",
    "brasília": "DF",
    "brasilia": "DF",
    "espírito santo": "ES",
    "espirito santo": "ES",
    "vitória": "ES",
    "vitoria": "ES",
    "goiás": "GO",
    "goias": "GO",
    "goiânia": "GO",
    "goiania": "GO",
    "maranhão": "MA",
    "maranhao": "MA",
    "são luís": "MA",
    "sao luis": "MA",
    "mato grosso do sul": "MS",
    "campo grande": "MS",
    "mato grosso": "MT",
    "cuiabá": "MT",
    "cuiaba": "MT",
    "minas gerais": "MG",
    "belo horizonte": "MG",
    "uberlândia": "MG",
    "uberlandia": "MG",
    "pará": "PA",
    "para": "PA",
    "belém": "PA",
    "belem": "PA",
    "paraíba": "PB",
    "paraiba": "PB",
    "joão pessoa": "PB",
    "joao pessoa": "PB",
    "paraná": "PR",
    "parana": "PR",
    "curitiba": "PR",
    "londrina": "PR",
    "maringá": "PR",
    "maringa": "PR",
    "pernambuco": "PE",
    "recife": "PE",
    "piauí": "PI",
    "piaui": "PI",
    "teresina": "PI",
    "rio de janeiro": "RJ",
    "niterói": "RJ",
    "niteroi": "RJ",
    "rio grande do norte": "RN",
    "natal": "RN",
    "rio grande do sul": "RS",
    "porto alegre": "RS",
    "rondônia": "RO",
    "rondonia": "RO",
    "porto velho": "RO",
    "roraima": "RR",
    "boa vista": "RR",
    "santa catarina": "SC",
    "florianópolis": "SC",
    "florianopolis": "SC",
    "joinville": "SC",
    "blumenau": "SC",
    "são paulo": "SP",
    "sao paulo": "SP",
    "campinas": "SP",
    "são josé dos campos": "SP",
    "sao jose dos campos": "SP",
    "barueri": "SP",
    "alphaville": "SP",
    "sergipe": "SE",
    "aracaju": "SE",
    "tocantins": "TO",
    "palmas": "TO",
}

VALID_BR_UFS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO",
    "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
    "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
}

URL_PATTERN = re.compile(r"^https?://[A-Za-z0-9.-]+(?::\d+)?(?:/[^\s]*)?$", re.IGNORECASE)

UNRESTRICTED_REMOTE_PATTERN = re.compile(
    r"\b(?:todo\s+o\s+brasil|qualquer\s+lugar(?:\s+do\s+brasil)?|qualquer\s+estado|"
    r"brasil\s+inteiro|remote\s+anywhere|full\s+remote\s+worldwide|worldwide)\b",
    re.IGNORECASE,
)

# Padrões de restrição geográfica explícita em vagas remotas
REMOTE_RESTRICTION_PATTERNS = [
    # Ex: "remoto apenas para residentes em SP", "exclusivo para moradores de São Paulo"
    re.compile(
        r"\b(?:apenas|somente|exclusivo|exclusivamente|restrit[oa])\s+"
        r"(?:para\s+)?(?:quem\s+(?:mora|reside)\s+|residentes?\s+|moradores?\s+|residir\s+|morar\s+|candidatos?\s+)?"
        r"(?:em|no|na|de|do|da)?(?:\s+(?:estado|cidade|regi[ãa]o|capital)\s+(?:de|do|da))?\s+"
        r"([A-Za-zÀ-ÿ\s,/()-]{2,50})",
        re.IGNORECASE,
    ),
    # Ex: "necessário residir em Curitiba/PR", "obrigatório morar em SP", "residir em MG"
    re.compile(
        r"\b(?:necess[áa]rio|obrigat[óo]rio|exig[êe]ncia|precisa)\s+"
        r"(?:residir|morar|estar\s+localizado|viver)\s+"
        r"(?:em|no|na)(?:\s+(?:estado|cidade|regi[ãa]o)\s+(?:de|do|da))?\s+"
        r"([A-Za-zÀ-ÿ\s,/()-]{2,50})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:residentes?|moradores?)\s+(?:em|no|na|de|do|da)"
        r"(?:\s+(?:estado|cidade|regi[ãa]o)\s+(?:de|do|da))?\s+"
        r"([A-Za-zÀ-ÿ\s,/()-]{2,50})",
        re.IGNORECASE,
    ),
    # Ex: "Remoto (somente SP)" ou "Remoto (apenas RJ)"
    re.compile(
        r"\b(?:remoto|home\s*office|remote)\s*[\(\[-]\s*(?:apenas|somente|exclusivo|only)\s+([A-Za-zÀ-ÿ\s,/]{2,30})[\)\]]?",
        re.IGNORECASE,
    ),
]

FOREIGN_REMOTE_PATTERNS = [
    (re.compile(r"\b(?:us|usa|u\.s\.|united\s+states)\s+only\b", re.IGNORECASE), "US"),
    (
        re.compile(
            r"\bmust\s+(?:reside|live|be\s+based|be\s+located|work\s+from)\s+in\s+(?:the\s+)?(?:us|usa|u\.s\.|united\s+states)\b",
            re.IGNORECASE,
        ),
        "US",
    ),
    (re.compile(r"\b(?:eu|europe|european\s+union)\s+only\b", re.IGNORECASE), "EU"),
    (
        re.compile(
            r"\bmust\s+(?:reside|live|be\s+based|be\s+located)\s+in\s+(?:the\s+)?(?:eu|europe|european\s+union)\b",
            re.IGNORECASE,
        ),
        "EU",
    ),
    (re.compile(r"\b(?:uk|united\s+kingdom)\s+only\b", re.IGNORECASE), "UK"),
    (re.compile(r"\bcanada\s+only\b", re.IGNORECASE), "CA"),
]

ONSITE_HYBRID_LOCATION_PATTERNS = [
    # Ex: "[Híbrido - SP]", "[Presencial - DF]", "Híbrido (Campinas/SP)", "Presencial em Florianópolis"
    re.compile(
        r"\b(?:h[íi]brido|hybrid|presencial|onsite|on-site)\s*(?:[-–:/(\[]+|em\s+|no\s+|na\s+)\s*([A-Za-zÀ-ÿ\s,/.-]{2,45})",
        re.IGNORECASE,
    ),
]


def sanitize_scraped_text(raw_text: Any) -> str:
    """
    Higieniza textos sujos provenientes de web scraping ou respostas de LLM:
    remove blocos script/style, tags HTML, decodifica entidades HTML e normaliza espaços.
    """
    if raw_text is None:
        return ""
    text = str(raw_text)
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_work_model(raw_model: str, context_text: str = "") -> str:
    """Normaliza a modalidade de trabalho em 'Remoto', 'Híbrido' ou 'Presencial'."""
    combined = f"{raw_model} {context_text}".lower()
    raw_lower = (raw_model or "").strip().lower()

    if any(k in raw_lower for k in ["híbrido", "hibrido", "hybrid"]):
        if "combinar" not in raw_lower:
            return "Híbrido"
    if any(k in raw_lower for k in ["presencial", "onsite", "on-site"]):
        return "Presencial"

    # Se o texto completo explicita híbrido ou presencial, corrige falsos remotos
    if re.search(r"\b(?:h[íi]brido|hybrid)\b", combined):
        return "Híbrido"
    if re.search(r"\b(?:presencial|onsite|on-site|100%\s+presencial)\b", combined) and not re.search(
        r"\b(?:remoto|remote|home\s*office)\b", combined
    ):
        return "Presencial"
    if any(k in combined for k in ["remoto", "remote", "home office"]):
        return "Remoto"

    return raw_model.strip() if raw_model and raw_model.strip() else "Remoto"


def _parse_locations_from_fragment(fragment: str) -> list[str]:
    """Extrai códigos UF (ou país) de um trecho textual como 'São Paulo ou RJ' ou 'Campinas/SP'."""
    found: list[str] = []
    # Corta o trecho na primeira palavra que indica fim da cláusula geográfica
    stop_split = re.split(
        r"\b(?:com\s+|para\s+atuar|para\s+vaga|regime|contrato|sal[áa]rio|benef[íi]cios|hor[áa]rio)\b",
        fragment,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    lower_frag = stop_split.lower()

    # 1. Checa nomes completos de estados e cidades mapeadas (ordenados do maior para o menor)
    for alias in sorted(BR_STATE_ALIASES.keys(), key=len, reverse=True):
        # Evita falso positivo da preposição "para" com o estado "Pará" sem acento
        if alias == "para" and not re.search(r"\bestado\s+do\s+para\b", lower_frag):
            continue
        if re.search(rf"\b{re.escape(alias)}\b", lower_frag):
            uf = BR_STATE_ALIASES[alias]
            if uf not in found:
                found.append(uf)

    # 2. Checa siglas explícitas de UF (ex: SP, RJ, MG, PR, SC, DF)
    # Para evitar colisão com preposições ("em", "de", "se", "to", "al", "ap", "pa"),
    # exige caixa alta para siglas ambíguas ou delimitadores claros como / - ( , "ou"
    ambiguous_ufs = {"SE", "TO", "AL", "AP", "PA", "MA", "PI", "am"}
    for match in re.finditer(r"\b([A-Za-z]{2})\b", stop_split):
        token = match.group(1)
        upper_tok = token.upper()
        if upper_tok in VALID_BR_UFS:
            if upper_tok in ambiguous_ufs and not token.isupper():
                continue
            if upper_tok not in found:
                found.append(upper_tok)

    return found


def extract_location_restriction(text: str, work_model: str = "Remoto") -> Optional[str]:
    """
    Detecta restrições geográficas via Regex em descrições e títulos de vagas.
    Exemplos detectados:
      - 'Remoto apenas para residentes em SP' -> 'SP'
      - '100% Remoto (exclusivo moradores de São Paulo ou RJ)' -> 'SP, RJ'
      - 'Remote - US Only' -> 'US'
      - '[Híbrido - SP]' / 'Presencial em Florianópolis' -> 'SP' / 'SC'
      - '100% Remoto para todo o Brasil (empresa sediada em SP)' -> None
    """
    cleaned_text = sanitize_scraped_text(text)
    if not cleaned_text:
        return None

    # 1. Restrições internacionais explícitas (US Only, EU Only, etc.)
    for pattern, country_code in FOREIGN_REMOTE_PATTERNS:
        if pattern.search(cleaned_text):
            return country_code

    # 2. Cláusulas explícitas de restrição de residência (mesmo em vagas remotas)
    detected_ufs: list[str] = []
    for pattern in REMOTE_RESTRICTION_PATTERNS:
        for match in pattern.finditer(cleaned_text):
            fragment = match.group(1)
            for uf in _parse_locations_from_fragment(fragment):
                if uf not in detected_ufs:
                    detected_ufs.append(uf)

    if detected_ufs:
        return ", ".join(detected_ufs)

    # 3. Se declara remoto irrestrito ("todo o Brasil", "worldwide") sem cláusula restritiva, não há restrição
    if UNRESTRICTED_REMOTE_PATTERN.search(cleaned_text) and work_model == "Remoto":
        return None

    # 4. Vagas Híbridas ou Presenciais exigem deslocamento local
    normalized_model = normalize_work_model(work_model, cleaned_text)
    if normalized_model in ("Híbrido", "Presencial"):
        for pattern in ONSITE_HYBRID_LOCATION_PATTERNS:
            for match in pattern.finditer(cleaned_text):
                fragment = match.group(1)
                for uf in _parse_locations_from_fragment(fragment):
                    if uf not in detected_ufs:
                        detected_ufs.append(uf)
        if detected_ufs:
            return ", ".join(detected_ufs)

    return None


class JobOpportunity(BaseModel):
    """
    Modelo padronizado e validado via Pydantic v2 + Regex para oportunidades coletadas via scraping.
    """

    id: str = ""
    title: str
    company: str = "Não informada"
    category: str = "Web3"  # "Cybersecurity", "Web3", "Bolsa", "Tech Geral"
    job_type: str = "Júnior"  # "Estágio", "Júnior", "Bounty", "Bolsa", "Freelance"
    work_model: str = "Remoto"  # "Remoto", "Híbrido", "Presencial"
    location_restriction: Optional[str] = Field(
        default=None,
        description="UF(s) ou país exigido para residência/atuação (ex: 'SP', 'SP, RJ', 'US'), ou None se irrestrito.",
    )
    description: str = ""
    url: str
    source: str = ""

    @field_validator("title", mode="before")
    @classmethod
    def validate_and_clean_title(cls, v: Any) -> str:
        cleaned = sanitize_scraped_text(v)
        if not cleaned:
            raise ValueError("O título da vaga não pode ser vazio após higienização.")
        return cleaned

    @field_validator("company", mode="before")
    @classmethod
    def validate_and_clean_company(cls, v: Any) -> str:
        cleaned = sanitize_scraped_text(v)
        return cleaned if cleaned else "Não informada"

    @field_validator("description", "source", "category", "job_type", mode="before")
    @classmethod
    def clean_text_fields(cls, v: Any) -> str:
        return sanitize_scraped_text(v)

    @field_validator("url", mode="before")
    @classmethod
    def validate_url(cls, v: Any) -> str:
        if v is None:
            raise ValueError("A URL da vaga é obrigatória.")
        cleaned = str(v).strip()
        if not URL_PATTERN.match(cleaned):
            raise ValueError(f"URL inválida para a vaga: '{cleaned}'")
        return cleaned

    @model_validator(mode="after")
    def enrich_and_validate_opportunity(self) -> "JobOpportunity":
        context = f"{self.title} {self.description}"
        self.work_model = normalize_work_model(self.work_model, context)

        if self.location_restriction is None:
            self.location_restriction = extract_location_restriction(context, self.work_model)
        else:
            self.location_restriction = sanitize_scraped_text(self.location_restriction) or None

        if not self.id:
            self.id = generate_job_id(url=self.url, title=self.title, company=self.company)

        return self


class MatchAnalysis(BaseModel):
    """
    Resultado estruturado e validado da análise de compatibilidade do Google Gemini.
    """

    match_score: int = Field(
        ...,
        ge=0,
        le=100,
        description="Nota de compatibilidade de 0 a 100 baseada nos requisitos vs currículo.",
    )
    job_type: str = Field(
        ...,
        description='Tipo e modalidade da oportunidade (ex: "Estágio / Remoto", "Júnior / Híbrido", "Bolsa de Pesquisa").',
    )
    area: str = Field(
        ...,
        description='Área de atuação (ex: "Cibersegurança", "Blockchain / Web3", "Tecnologia").',
    )
    company_or_org: str = Field(
        ...,
        description="Nome da empresa contratante ou instituição promotora.",
    )
    analysis_summary: str = Field(
        ...,
        description="Resumo conciso de 2 a 3 linhas em português explicando a compatibilidade e justificativa.",
    )
    is_approved: bool = Field(
        ...,
        description="True se match_score >= 60 e for compatível com perfil, modalidade e localização do candidato.",
    )

    @field_validator("match_score", mode="before")
    @classmethod
    def parse_dirty_score(cls, v: Any) -> Any:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return int(round(v))
        if isinstance(v, str):
            match = re.search(r"-?\d+", v.strip())
            if match:
                return int(match.group(0))
        return v

    @field_validator("job_type", "area", "company_or_org", "analysis_summary", mode="before")
    @classmethod
    def sanitize_llm_strings(cls, v: Any) -> str:
        cleaned = sanitize_scraped_text(v)
        if not cleaned:
            raise ValueError("Campos textuais obrigatórios da análise não podem ser vazios.")
        return cleaned

    @model_validator(mode="after")
    def enforce_approval_threshold(self) -> "MatchAnalysis":
        if self.match_score < 60:
            self.is_approved = False
        return self


def parse_dirty_llm_json(raw_text: str) -> MatchAnalysis:
    """
    Extrai e valida o JSON retornado pelo LLM mesmo quando envolto em blocos Markdown
    (```json ... ```) ou texto explicativo extra ao redor.
    """
    if not raw_text or not raw_text.strip():
        raise ValueError("Resposta vazia recebida do LLM.")

    cleaned = raw_text.strip()
    # Remove cercas markdown ```json ... ``` se presentes
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        json_candidate = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        json_candidate = brace_match.group(0) if brace_match else cleaned

    parsed_dict = json.loads(json_candidate)
    return MatchAnalysis.model_validate(parsed_dict)
