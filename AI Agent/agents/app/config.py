"""Configuration for the Restaurant Agent."""

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""
    
    # App
    app_name: str = "Restaurant Agent"
    version: str = "1.0.0"
    
    # Server
    host: str = "0.0.0.0"
    port: int = 8001
    
    # Which model provider to use: "anthropic" (Claude), "ollama" (a local
    # model) or "openai" (OpenAI or any OpenAI-compatible service).
    llm_provider: str = "openai"

    # LLM - Anthropic (Claude). Credentials come from ANTHROPIC_API_KEY or an
    # `ant auth login` profile, which the Anthropic SDK finds by itself.
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "medium"  # low | medium | high | xhigh | max
    anthropic_max_tokens: int = 16000

    # LLM - Ollama (local models through its OpenAI-compatible API)
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "qwen2.5"

    # LLM - OpenAI (OPENAI_BASE_URL, read by the OpenAI SDK, points it at
    # another OpenAI-compatible service)
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    openai_temperature: float = 0.7
    openai_max_tokens: int = 2000
    
    # MCP Server: the full URL of its streamable-HTTP endpoint
    mcp_server_url: str = "http://localhost:8080/mcp"
    mcp_api_key: str = ""
    
    # Logging
    log_level: str = "INFO"
    
    # Debug
    debug: bool = False
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "allow"


class AgentConfig(BaseModel):
    """Agent configuration model."""
    
    version: str = "1.0"
    llm: dict = {}
    agents: dict = {}
    tools: dict = {}
    intents: dict = {}
    
    @classmethod
    def from_yaml(cls, path: str = "config/agents.yaml") -> "AgentConfig":
        """Load configuration from YAML file."""
        config_path = Path(path)
        if config_path.exists():
            with open(config_path) as f:
                data = yaml.safe_load(f)
            return cls(**data) if data else cls()
        return cls()


def get_settings() -> Settings:
    """Get application settings (cached)."""
    return Settings()


@lru_cache()
def load_agent_config(path: str = "config/agents.yaml") -> AgentConfig:
    """Load agent configuration from YAML (cached)."""
    return AgentConfig.from_yaml(path)
