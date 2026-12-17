"""Choosing the model provider with LLM_PROVIDER."""

import pytest
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from agents.factory import CLAUDE_FALLBACK_BETA, create_llm
from app.config import Settings


@pytest.fixture(autouse=True)
def no_env_file(monkeypatch, tmp_path):
    # Don't let a developer's .env or exported settings leak into these tests.
    monkeypatch.chdir(tmp_path)
    for name in ["LLM_PROVIDER", "ANTHROPIC_MODEL", "ANTHROPIC_EFFORT", "OLLAMA_MODEL", "OLLAMA_BASE_URL",
                 "OPENAI_MODEL", "OPENAI_BASE_URL"]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")


def payload(llm):
    return {k: v for k, v in llm._get_request_payload([("human", "hi")]).items() if k != "messages"}


def test_anthropic_defaults_to_claude_opus_with_effort_and_fallbacks(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)  # `ant auth login` users have no key set
    llm = create_llm(Settings(llm_provider="anthropic"))

    assert isinstance(llm, ChatAnthropic)
    sent = payload(llm)
    assert sent["model"] == "claude-opus-5-5"
    assert sent["output_config"] == {"effort": "medium"}
    assert sent["betas"] == [CLAUDE_FALLBACK_BETA]
    assert sent["fallbacks"] == "default"
    assert sent["max_tokens"] == 16000
    # Current Claude models reject sampling settings and disabled thinking.
    assert "temperature" not in sent and "thinking" not in sent


def test_anthropic_model_and_effort_are_configurable(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "Anthropic")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
    monkeypatch.setenv("ANTHROPIC_EFFORT", "low")
    sent = payload(create_llm(Settings()))
    assert sent["model"] == "claude-haiku-5-5"
    assert sent["output_config"] == {"effort": "low"}


def test_ollama_uses_local_openai_compatible_api():
    llm = create_llm(Settings(llm_provider="ollama"))
    assert isinstance(llm, ChatOpenAI)
    assert llm.model_name == "qwen2.5"
    assert llm.openai_api_base == "http://localhost:11434/v1"


def test_openai_is_the_default_provider():
    llm = create_llm(Settings())
    assert isinstance(llm, ChatOpenAI)
    assert llm.model_name == "gpt-4o"


def test_unknown_provider_is_a_clear_error():
    with pytest.raises(ValueError, match="anthropic, ollama, openai"):
        create_llm(Settings(llm_provider="gemini"))
