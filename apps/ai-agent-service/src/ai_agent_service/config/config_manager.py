"""Configuration management.

Same job as the reference project's ``config_manager``: find the YAML, load it,
and give the rest of the code a typed way in. Secrets are handled differently,
for a reason worth writing down.

The reference wrote ``${OPENAI_API_KEY}`` into its YAML, expanded it at load
with ``os.path.expandvars``, then replaced anything still unresolved with
``None``. A forgotten variable therefore became a ``None`` that travelled
quietly until some provider call failed with a confusing message.

Here the YAML holds no secrets and no placeholders. ``.env`` is loaded once,
into the environment, and each LangChain integration reads its own key from
there. :func:`require_api_key` is the one checkpoint, and it raises at the
moment a provider is requested, naming the variable that is missing.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# The service home holds config/, data/btc and .env. This file is at
# <home>/src/ai_agent_service/config/config_manager.py; a container sets
# AGENT_HOME because its code and its data are copied to different places.
ROOT = Path(os.environ.get("AGENT_HOME") or Path(__file__).resolve().parents[3]).resolve()
CONFIG_DIR = ROOT / "config"
MODELS_YAML = CONFIG_DIR / "models.yaml"
LANES_YAML = CONFIG_DIR / "lanes.yaml"
KNOWLEDGE_YAML = CONFIG_DIR / "knowledge.yaml"
# Every prompt a model is given, in the repository's config/prompts/agent;
# a container copies that folder and sets PROMPTS_DIR to it.
PROMPTS_DIR = Path(os.environ.get("PROMPTS_DIR") or ROOT.parents[1] / "config" / "prompts" / "agent").resolve()

# Loaded once, here. override=False leaves a variable that is already set
# alone, so an IDE run configuration, the shell and CI can each override .env
# without anyone editing the file.
load_dotenv(ROOT / ".env", override=False)


def btc_data_dir() -> Path:
    """The organisers' pack: catalogue, CRM seed, policy corpus, reference mock.

    It is the grading contract, and the catalogue, CRM and order servers wrap its ``mock_tools.py``.
    Its data folders are committed under ``data/btc`` so a clone and the
    deployed service both run without it; ``BTC_DATA_DIR`` points elsewhere,
    at a newer pack, without editing the repository.
    """
    raw = os.environ.get("BTC_DATA_DIR")
    return Path(raw).expanduser().resolve() if raw else ROOT / "data" / "btc"



def handoff_auto_accept() -> bool:
    """``HANDOFF_AUTO_ACCEPT``: a handoff is accepted by the system the moment it is made, for test runs.

    Off (the product): ``handoff.transfer`` waits for a consultant to accept in
    the console, and the agent only drafts for them (copilot). On: the transfer
    is still made and recorded (ticket, Handoff Brief, the trace's
    ``handoff.transfer``), accepted by ``auto``, and the agent goes on
    answering, so a scripted or UI test runs to its end without a person and
    can be repeated. Read on every handoff, so a restart is not needed.
    """
    return os.environ.get("HANDOFF_AUTO_ACCEPT", "").strip().lower() in ("1", "true", "yes", "on")

def review_head_start() -> float:
    """``REVIEW_HEAD_START_MS``: how long a review may run before its sentence is said; 0 says it at once."""
    raw = os.environ.get("REVIEW_HEAD_START_MS", "").strip()
    return max(0.0, float(raw) / 1000) if raw else 0.0


def kb_dir() -> Path:
    """The approved knowledge versions, ``data/kb/v<N>.jsonl``."""
    return ROOT / "data" / "kb"


def embedding_dir() -> Path:
    """Where the embedding model's files live: ``models/embedding`` under the
    service home, or ``EMBEDDING_MODELS_DIR`` (a volume in the container, as
    for the voice models, so a restart does not download it again)."""
    raw = os.environ.get("EMBEDDING_MODELS_DIR")
    return Path(raw).expanduser().resolve() if raw else ROOT / "models" / "embedding"

# Provider id -> the environment variable holding its key. For the chat
# providers it is the one each LangChain integration reads by itself; the
# Decisions API is outside LangChain, so src/llm/decisions.py reads it through here.
PROVIDER_ENV_VAR = {
    "anthropic": "ANTHROPIC_API_KEY",
    "google_genai": "GOOGLE_API_KEY",
    "groq": "GROQ_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
    "openai": "OPENAI_API_KEY",
}


class Secrets(BaseSettings):
    """API keys, read from the environment.

    All optional: a run that touches one provider should not demand keys for
    the other two. The check happens at the point of use instead.
    """

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    groq_api_key: str | None = None
    nvidia_api_key: str | None = None
    openai_api_key: str | None = None
    ai_gateway_api_key: str | None = None


class RateLimits(BaseModel):
    """What one provider is believed to allow, per minute.

    Defaults are deliberately cautious. Replace them with what was actually
    measured against the provider, not with a number from a blog post: Google's own rate-limit page no longer publishes figures,
    and NVIDIA states that limits vary per model and are unpublished.
    """

    requests_per_minute: int = 30
    input_tokens_per_minute: int = 100_000
    output_tokens_per_minute: int = 50_000
    input_token_price_per_million: float = 0.0
    output_token_price_per_million: float = 0.0


class RateLimiterSettings(BaseModel):
    """How the shared limiter behaves. One policy for the whole process.

    Not per provider: the reason for leaving headroom is that our count and the
    provider's never agree exactly, and that is true of all of them.
    """

    model_config = {"extra": "forbid"}

    buffer_percentage: float = Field(
        ge=0.0,
        lt=1.0,
        description="Fraction of every published limit left unused",
    )


class Generation(BaseModel):
    """The parameters of one model call.

    Every field is optional here so that a provider or an agent can override
    one number without restating the rest. The values themselves live in
    ``config/models.yaml``: ``defaults`` supplies each one, a provider block
    narrows it where the provider forces our hand, and an agent block sets what
    that agent needs. Nothing falls back to a number written in Python, which
    is the point — a hard number in code is a number nobody can find.

    Three rules the loader enforces, each for a failure already seen:

    - **Unknown keys are refused.** ``max_token:`` for ``max_tokens:`` would
      otherwise be ignored in silence and the call would run on the default,
      which is exactly the class of bug this block exists to prevent.
    - **Every field must be set somewhere.** A field nobody sets raises at
      load, rather than quietly handing the decision to the provider.
    - **An explicit ``null`` means "do not send this one".** ``ChatNVIDIA``
      forwards unrecognised keyword arguments into the request body, so
      ``max_retries`` has to be absent for it rather than zero.
    """

    model_config = {"extra": "forbid"}

    temperature: float | None = None
    max_tokens: int | None = None
    timeout: float | None = None
    max_retries: int | None = None
    reasoning_effort: str | None = None
    use_responses_api: bool | None = None
    service_tier: str | None = None
    # Responses API only. store false keeps no conversation on OpenAI's side; include
    # ["reasoning.encrypted_content"] then returns each reasoning item encrypted, and output_version "responses/v1"
    # keeps it on the message, so the next request of a tool loop carries it back (interleaved thinking).
    store: bool | None = None
    include: list[str] | None = None
    output_version: str | None = None

    def merge(self, other: "Generation") -> "Generation":
        """This block, with everything *other* actually states laid over it.

        "States" means present in the YAML, so an explicit ``null`` overrides a
        number, which a plain "is it None" test could not express.
        """
        return Generation(
            **{
                **self.model_dump(exclude_unset=True),
                **other.model_dump(exclude_unset=True),
            }
        )


class ProviderConfig(BaseModel):
    """One provider block from ``config/models.yaml``."""

    label: str
    models_url: str = Field(description="Endpoint that lists the available models")
    models: list[str] = Field(default_factory=list)
    rate_limits: RateLimits = Field(default_factory=RateLimits)
    # What this provider forces on every agent routed to it. Keep it to the
    # fields the provider genuinely constrains; preferences belong to the agent.
    generation: Generation = Field(default_factory=Generation)
    # A ceiling this provider will not accept in a single request, as opposed
    # to what an agent would like. Set it only where the provider rejects the
    # request outright; the smaller of this and the agent's max_tokens is sent.
    max_output_tokens: int | None = None
    # What one model of this provider forces, whichever agent it serves, merged last: gpt-6.1-sol takes no
    # reasoning effort "none" and calls tools only on the Responses API (OpenAI's latest-model guide, 2026-11).
    model_generation: dict[str, Generation] = Field(default_factory=dict)


class AgentModel(BaseModel):
    """Which model one agent uses, and what that agent needs from a call."""

    provider: str
    model: str
    generation: Generation = Field(default_factory=Generation)


class ModelChoice(BaseModel):
    """A provider and one of its models, nothing else."""

    model_config = {"extra": "forbid"}

    provider: str
    model: str


class Profile(BaseModel):
    """One model for a set of agents, chosen by ``AGENT_PROFILE`` (a laptop on a free key).

    ``overrides`` gives an agent a model of its own instead: a free tier
    counts requests per model and per day, so an agent that makes many calls
    can spend another model's quota.
    """

    model_config = {"extra": "forbid"}

    provider: str
    model: str
    agents: list[str] = Field(min_length=1)
    overrides: dict[str, ModelChoice] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _one_model_per_agent(self) -> "Profile":
        both = sorted(set(self.agents) & set(self.overrides))
        if both:
            raise ValueError(f"{', '.join(both)} listed both in agents and in overrides; keep one")
        return self


#: Names the profile of ``config/models.yaml`` this process runs under; unset runs the file as written.
PROFILE_ENV = "AGENT_PROFILE"
#: One chat model for every agent, from the environment: the organisers run the system on their own key and choose
#: the model without editing a file. Set both or neither; it wins over the file and over ``AGENT_PROFILE``. The
#: rubric judge keeps its own model (it only runs with ``run_eval.py --judge``), and the policy guard, which calls
#: OpenAI's Decisions API rather than a chat model, keeps ``evaluators.policy``.
LLM_PROVIDER_ENV = "LLM_PROVIDER"
LLM_MODEL_ENV = "LLM_MODEL"
LLM_ENV_EXEMPT = frozenset({"judge"})


class EvaluationProvider(BaseModel):
    """A service that hosts evaluation models: typed answers, no text."""

    model_config = {"extra": "forbid"}

    label: str
    models: list[str] = Field(default_factory=list)
    rate_limits: RateLimits = Field(default_factory=RateLimits)


class Evaluator(BaseModel):
    """Which evaluation model one component asks, and how long it waits."""

    model_config = {"extra": "forbid"}

    provider: str
    model: str
    timeout: float = Field(gt=0, description="Seconds before the caller falls back")


class VoiceConfig(BaseModel):
    """The local voice models a call starts with."""

    model_config = {"extra": "forbid"}

    asr: str = "zipformer-30m"
    endpointing: str = "smart"
    barge_in_ms: int = Field(default=400, ge=100, le=2000)
    min_interruption_words: int = Field(default=2, ge=0, le=6)
    false_interruption_ms: int = Field(default=2500, ge=500, le=10000)
    tts: str = "vieneu:"
    lexicon: dict[str, Any] = Field(default_factory=dict)


class KnowledgeRetrieval(BaseModel):
    """How the knowledge base searches."""

    model_config = {"extra": "forbid"}

    top_k: int = Field(default=5, ge=1, le=10)
    fusion_k: int = Field(default=60, ge=1)
    k1: float = Field(default=1.2, gt=0)
    b: float = Field(default=0.75, ge=0, le=1)
    accents: bool = True
    #: θ on the best passage's cosine, with an embedding model.
    abstain_cosine: float = Field(default=0.0, ge=0, le=1)
    #: θ on the best passage's share of the question, keyword-only.
    abstain_coverage: float = Field(default=0.0, ge=0, le=1)


class KnowledgeEmbedding(BaseModel):
    """The local embedding model: where it comes from and how it runs."""

    model_config = {"extra": "forbid"}

    repo: str
    #: The folder under :func:`embedding_dir` that holds it.
    name: str
    model_file: str
    threads: int = Field(default=2, ge=1, le=16)


class KnowledgeConfig(BaseModel):
    """All of ``config/knowledge.yaml``."""

    model_config = {"extra": "forbid"}

    #: The approved entries in force: ``data/kb/v<version>.jsonl``.
    version: int = Field(ge=0)
    retrieval: KnowledgeRetrieval = Field(default_factory=KnowledgeRetrieval)
    #: None runs keyword-only.
    embedding: KnowledgeEmbedding | None = None


class ModelsConfig(BaseModel):
    """All of ``config/models.yaml``."""

    defaults: Generation
    rate_limiter: RateLimiterSettings
    providers: dict[str, ProviderConfig]
    agents: dict[str, AgentModel] = Field(default_factory=dict)
    evaluation_providers: dict[str, EvaluationProvider] = Field(default_factory=dict)
    evaluators: dict[str, Evaluator] = Field(default_factory=dict)
    voice: VoiceConfig = Field(default_factory=VoiceConfig)
    profiles: dict[str, Profile] = Field(default_factory=dict)

    def profile(self) -> Profile | None:
        """The profile ``AGENT_PROFILE`` names, or None; a name the file does not have is an error."""
        name = os.environ.get(PROFILE_ENV, "").strip()
        if not name:
            return None
        if name not in self.profiles:
            known = ", ".join(sorted(self.profiles)) or "none"
            raise KeyError(f"{PROFILE_ENV}={name!r} is not a profile in {MODELS_YAML}. Known: {known}")
        return self.profiles[name]

    def evaluator_config(self, name: str) -> dict[str, Any]:
        """The resolved block for evaluator *name*, ready for ``src.llm.decisions``.

        Refuses a model its provider does not list, for the same reason the
        Admin page does: a model nobody put in the file is one nobody checked.
        """
        try:
            routing = self.evaluators[name]
        except KeyError:
            known = ", ".join(sorted(self.evaluators)) or "none"
            raise KeyError(
                f"No evaluation model configured for {name!r} in {MODELS_YAML}. "
                f"Configured: {known}"
            ) from None
        try:
            block = self.evaluation_providers[routing.provider]
        except KeyError:
            known = ", ".join(sorted(self.evaluation_providers)) or "none"
            raise KeyError(
                f"Evaluation provider {routing.provider!r} is not in {MODELS_YAML}. "
                f"Known: {known}"
            ) from None
        if routing.model not in block.models:
            raise ValueError(
                f"{MODELS_YAML}: {routing.model!r} is not listed under "
                f"evaluation_providers.{routing.provider}.models"
            )
        return {
            "provider": routing.provider,
            "model": routing.model,
            "timeout": routing.timeout,
            "rate_limits": {
                **block.rate_limits.model_dump(),
                "buffer_percentage": self.rate_limiter.buffer_percentage,
            },
        }

    def env_model(self) -> tuple[str, str] | None:
        """``(LLM_PROVIDER, LLM_MODEL)`` when both are set, None when neither is; one alone is an error."""
        provider = os.environ.get(LLM_PROVIDER_ENV, "").strip()
        model = os.environ.get(LLM_MODEL_ENV, "").strip()
        if not provider and not model:
            return None
        if not provider or not model:
            raise KeyError(f"Set both {LLM_PROVIDER_ENV} and {LLM_MODEL_ENV}, or neither "
                           f"({LLM_PROVIDER_ENV}={provider!r}, {LLM_MODEL_ENV}={model!r})")
        if provider not in self.providers:
            known = ", ".join(sorted(self.providers))
            raise KeyError(f"{LLM_PROVIDER_ENV}={provider!r} is not a provider in {MODELS_YAML}. Known: {known}")
        return provider, model

    def agent(self, name: str) -> AgentModel:
        """The routing of agent *name*: ``LLM_PROVIDER``/``LLM_MODEL`` when set, else the active profile's model when
        the profile lists or overrides it, else the file."""
        try:
            routing = self.agents[name]
        except KeyError:
            known = ", ".join(sorted(self.agents)) or "none"
            raise KeyError(
                f"No model configured for agent {name!r} in {MODELS_YAML}. "
                f"Configured agents: {known}"
            ) from None
        chosen = self.env_model()
        if chosen is not None and name not in LLM_ENV_EXEMPT:
            return routing.model_copy(update={"provider": chosen[0], "model": chosen[1]})
        profile = self.profile()
        if profile is None:
            return routing
        if name in profile.overrides:
            own = profile.overrides[name]
            return routing.model_copy(update={"provider": own.provider, "model": own.model})
        if name in profile.agents:
            return routing.model_copy(update={"provider": profile.provider, "model": profile.model})
        return routing

    def agent_llm_config(self, name: str) -> dict[str, Any]:
        """The config block for *name*, ready for ``LLMFactory.create_llm``."""
        routing = self.agent(name)
        return self.llm_config(routing.provider, routing.model, agent=name)

    def provider(self, name: str) -> ProviderConfig:
        try:
            return self.providers[name]
        except KeyError:
            known = ", ".join(sorted(self.providers))
            raise KeyError(
                f"Provider {name!r} is not in {MODELS_YAML}. Known: {known}"
            ) from None

    def llm_config(
        self, provider: str, model: str, agent: str | None = None
    ) -> dict[str, Any]:
        """Build the config block ``LLMFactory.create_llm`` expects.

        Three layers, each narrower than the last: the system ``defaults``, then
        what the provider forces, then what the agent asks for. Passing *agent*
        is what keeps an agent's own numbers with it when the model picker sends
        it to a different provider, rather than silently reverting to defaults.
        """
        block = self.provider(provider)

        generation = self.defaults.merge(block.generation)
        if agent is not None:
            generation = generation.merge(self.agent(agent).generation)
        if model in block.model_generation:
            generation = generation.merge(block.model_generation[model])

        unset = [
            field
            for field in Generation.model_fields
            if field not in generation.model_fields_set
        ]
        if unset:
            raise ValueError(
                f"{MODELS_YAML}: {', '.join(unset)} is not set for "
                f"{agent or provider}. Give it a value under `defaults:`, under "
                f"the provider, or under the agent — or write `null` to send "
                f"the call without it."
            )

        settings = generation.model_dump()
        ceiling = block.max_output_tokens
        wanted = settings["max_tokens"]
        if ceiling is not None and wanted is not None and wanted > ceiling:
            # The agent asked for more than the provider will accept. Saying so
            # out loud matters: the alternative is a call refused for a reason
            # that appears nowhere near the number that caused it.
            logger.info(
                "%s caps a single request at %d output tokens; %s asked for %d",
                provider,
                ceiling,
                agent or model,
                wanted,
            )
            settings["max_tokens"] = ceiling

        return {
            "provider": provider,
            "model": model,
            **settings,
            "rate_limits": {
                **block.rate_limits.model_dump(),
                "buffer_percentage": self.rate_limiter.buffer_percentage,
            },
        }


@lru_cache(maxsize=1)
def secrets() -> Secrets:
    """The process-wide secrets, read once."""
    return Secrets()


def has_api_key(provider: str) -> bool:
    """Whether this provider is usable, without raising.

    The model picker needs to ask rather than find out: offering a model whose
    key is absent turns a choice into an error the person cannot act on.
    """
    field = PROVIDER_ENV_VAR.get(provider)
    return bool(field and getattr(secrets(), field.lower(), None))


def require_api_key(provider: str) -> str:
    """Return the key for *provider*, or say exactly what is missing."""
    env_var = PROVIDER_ENV_VAR.get(provider)
    if env_var is None:
        known = ", ".join(sorted(PROVIDER_ENV_VAR))
        raise KeyError(f"Unknown provider {provider!r}. Known providers: {known}")

    value = getattr(secrets(), env_var.lower())
    if not value:
        raise RuntimeError(
            f"{env_var} is not set, so provider {provider!r} cannot be used.\n"
            f"Add it to {ROOT / '.env'} (see .env.example), or set it in your "
            f"IDE run configuration."
        )
    return value


def _load_yaml(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_prompt(name: str) -> str:
    """A prompt file under :data:`PROMPTS_DIR`, as written: CRLF read as LF, and
    the file's final newline is not part of the prompt."""
    path = PROMPTS_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"Missing prompt {path}")
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").removesuffix("\n")


def load_prompt_yaml(name: str) -> Any:
    """A YAML file of prompt fragments under :data:`PROMPTS_DIR`."""
    return yaml.safe_load(load_prompt(name)) or {}


@lru_cache(maxsize=1)
def get_models_config() -> ModelsConfig:
    """Parse ``config/models.yaml``, validating its shape."""
    return ModelsConfig.model_validate(_load_yaml(MODELS_YAML))


@lru_cache(maxsize=1)
def get_knowledge_config() -> KnowledgeConfig:
    """Parse ``config/knowledge.yaml``, validating its shape; ``KNOWLEDGE_VERSION`` picks another version for one process."""
    config = KnowledgeConfig.model_validate(_load_yaml(KNOWLEDGE_YAML))
    version = os.environ.get("KNOWLEDGE_VERSION")
    return config.model_copy(update={"version": int(version)}) if version else config


@lru_cache(maxsize=1)
def get_lanes() -> dict[str, frozenset[str]]:
    """Parse ``config/lanes.yaml``: lane name to the tools it may call."""
    raw = _load_yaml(LANES_YAML).get("lanes") or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{LANES_YAML}: 'lanes' must be a mapping of lane to tool list")
    return {str(lane): frozenset(str(t) for t in (tools or [])) for lane, tools in raw.items()}
