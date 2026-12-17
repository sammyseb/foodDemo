"""Turn model-provider errors into messages a person can act on."""

import os

import anthropic
import openai

from app.config import get_settings


def _model_name() -> str:
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    if provider == "ollama":
        return f"Ollama at {settings.ollama_base_url}"
    if provider == "anthropic":
        return "Claude (Anthropic API)"
    # OPENAI_BASE_URL (read by the OpenAI SDK) may point at Ollama or another service.
    base_url = os.environ.get("OPENAI_BASE_URL")
    return f"the OpenAI-compatible API at {base_url}" if base_url else "the OpenAI API"


def describe_error(error: BaseException) -> str:
    """A clear message for common model errors; other errors keep their own text."""
    provider = get_settings().llm_provider.strip().lower()

    if isinstance(error, (openai.APIConnectionError, anthropic.APIConnectionError)):
        uses_ollama = provider == "ollama" or "11434" in os.environ.get("OPENAI_BASE_URL", "")
        hint = " Is Ollama running? Open the Ollama app or run `ollama serve`." if uses_ollama else ""
        return f"Couldn't reach the AI model ({_model_name()}).{hint}"

    if isinstance(error, (openai.AuthenticationError, anthropic.AuthenticationError)):
        return f"The AI model ({_model_name()}) rejected the API key or sign-in. Check the agent's credentials."

    if isinstance(error, (openai.RateLimitError, anthropic.RateLimitError)):
        return (
            f"The AI model ({_model_name()}) is refusing requests: it's rate-limited or the account "
            "has no credit left. Try again later or check the account's billing."
        )

    if isinstance(error, (openai.NotFoundError, anthropic.NotFoundError)):
        hint = " Download it with `ollama pull <model>`." if provider == "ollama" else ""
        return f"The AI model ({_model_name()}) doesn't have the model this agent is set to use.{hint}"

    return str(error) or type(error).__name__
