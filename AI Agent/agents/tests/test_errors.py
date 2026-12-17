"""Model errors become messages that say what to check."""

import httpx
import openai
import pytest

from app.errors import describe_error


@pytest.fixture
def provider(monkeypatch):
    def use(name):
        monkeypatch.setenv("LLM_PROVIDER", name)

    return use


def openai_error(cls, status):
    request = httpx.Request("POST", "http://localhost:11434/v1/chat/completions")
    return cls("boom", response=httpx.Response(status, request=request), body=None)


def test_unreachable_ollama_says_to_start_it(provider):
    provider("ollama")
    error = openai.APIConnectionError(request=httpx.Request("POST", "http://localhost:11434/v1/chat/completions"))
    message = describe_error(error)
    assert "Couldn't reach the AI model (Ollama at http://localhost:11434/v1)" in message
    assert "ollama serve" in message


def test_unreachable_claude(provider):
    import anthropic

    provider("anthropic")
    error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    assert describe_error(error) == "Couldn't reach the AI model (Claude (Anthropic API))."


def test_auth_credit_and_missing_model(provider):
    provider("openai")
    assert "rejected the API key" in describe_error(openai_error(openai.AuthenticationError, 401))
    assert "no credit left" in describe_error(openai_error(openai.RateLimitError, 429))
    provider("ollama")
    assert "ollama pull" in describe_error(openai_error(openai.NotFoundError, 404))


def test_other_errors_keep_their_text():
    assert describe_error(ValueError("something specific")) == "something specific"
    assert describe_error(RuntimeError()) == "RuntimeError"
