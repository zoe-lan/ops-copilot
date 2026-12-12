"""Central configuration. Values come from environment variables / .env (never hard-code keys)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Settings:
    # --- LLM provider ---------------------------------------------------------------
    provider: str                       # "azure" | "openai" | "offline"
    chat_model: str                     # OpenAI model name, e.g. gpt-4o
    embed_model: str                    # e.g. text-embedding-3-small
    openai_api_key: str
    azure_endpoint: str
    azure_api_key: str
    azure_api_version: str
    azure_chat_deployment: str
    azure_embed_deployment: str
    # --- retrieval / routing thresholds ------------------------------------------------
    top_k: int = 5
    classifier_llm_threshold: float = 0.45   # below this, GPT-4o adjudicates between router candidates
    classifier_floor: float = 0.30           # below this (offline), analyst must confirm the category
    temperature: float = 0.1
    # --- paths ---------------------------------------------------------------------------
    root: Path = ROOT
    data_dir: Path = field(default=ROOT / "data")
    index_dir: Path = field(default=ROOT / ".index")
    db_path: Path = field(default=ROOT / ".index" / "copilot.db")

    @property
    def llm_enabled(self) -> bool:
        return self.provider in ("azure", "openai")

    @property
    def backend_tag(self) -> str:
        """Embedding backend tag – one vector collection per backend."""
        return "openai" if self.llm_enabled else "lsa"

    @property
    def model_label(self) -> str:
        if self.provider == "azure":
            return f"Azure OpenAI · {self.azure_chat_deployment}"
        if self.provider == "openai":
            return f"OpenAI · {self.chat_model}"
        return "Offline template mode (no LLM)"


def get_settings() -> Settings:
    provider = _env("LLM_PROVIDER", "auto").lower()
    if provider == "auto":
        if _env("AZURE_OPENAI_ENDPOINT") and _env("AZURE_OPENAI_API_KEY"):
            provider = "azure"
        elif _env("OPENAI_API_KEY"):
            provider = "openai"
        else:
            provider = "offline"
    return Settings(
        provider=provider,
        chat_model=_env("OPENAI_CHAT_MODEL", "gpt-4o"),
        embed_model=_env("OPENAI_EMBED_MODEL", "text-embedding-3-small"),
        openai_api_key=_env("OPENAI_API_KEY"),
        azure_endpoint=_env("AZURE_OPENAI_ENDPOINT"),
        azure_api_key=_env("AZURE_OPENAI_API_KEY"),
        azure_api_version=_env("AZURE_OPENAI_API_VERSION", "2024-10-21"),
        azure_chat_deployment=_env("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4o"),
        azure_embed_deployment=_env("AZURE_OPENAI_EMBED_DEPLOYMENT", "text-embedding-3-small"),
    )
