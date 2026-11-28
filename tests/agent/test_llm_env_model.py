"""LLM_PROVIDER / LLM_MODEL: the organisers choose one chat model for every agent from the environment."""

import pytest

from ai_agent_service.config.config_manager import LLM_ENV_EXEMPT, get_models_config


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "AGENT_PROFILE"):
        monkeypatch.delenv(name, raising=False)


def test_unset_runs_the_file_as_written():
    models = get_models_config()
    assert models.env_model() is None
    for name, routing in models.agents.items():
        assert (models.agent(name).provider, models.agent(name).model) == (routing.provider, routing.model)


def test_both_set_moves_every_agent_but_the_judge(monkeypatch):
    models = get_models_config()
    monkeypatch.setenv("LLM_PROVIDER", "google_genai")
    monkeypatch.setenv("LLM_MODEL", "gemini-test")
    for name, routing in models.agents.items():
        moved = models.agent(name)
        if name in LLM_ENV_EXEMPT:
            assert (moved.provider, moved.model) == (routing.provider, routing.model)
        else:
            assert (moved.provider, moved.model) == ("google_genai", "gemini-test")
            assert moved.generation == routing.generation  # the agent keeps its own numbers


def test_env_wins_over_the_profile(monkeypatch):
    models = get_models_config()
    monkeypatch.setenv("AGENT_PROFILE", "local")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_MODEL", "gpt-4.1-mini")
    assert (models.agent("advisor").provider, models.agent("advisor").model) == ("openai", "gpt-4.1-mini")
    assert models.agent_llm_config("advisor")["model"] == "gpt-4.1-mini"


@pytest.mark.parametrize("env", [{"LLM_PROVIDER": "openai"}, {"LLM_MODEL": "gpt-4.1-mini"},
                                 {"LLM_PROVIDER": "nowhere", "LLM_MODEL": "x"}])
def test_half_set_or_unknown_provider_is_refused(monkeypatch, env):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(KeyError):
        get_models_config().agent("advisor")
