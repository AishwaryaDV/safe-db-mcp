"""Configuration: non-secret settings from config.yaml, secrets from .env.

``config.yaml`` holds the database registry and limits; ``.env`` holds secrets and runtime
switches. Both are loaded through pydantic so the rest of the code sees typed objects.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseConfig(BaseModel):
    """A single SQLite database the server is allowed to expose."""

    name: str
    path: str
    description: str = ""


class Limits(BaseModel):
    """Guardrails applied to every query (enforced by the safety layer in P2)."""

    max_rows_default: int = 100
    max_rows_cap: int = 1000
    timeout_s: float = 3
    max_sql_chars: int = 4000
    max_cell_chars: int = 500
    sample_rows_default: int = 3


class AppConfig(BaseModel):
    """The parsed contents of config.yaml."""

    databases: list[DatabaseConfig] = Field(default_factory=list)
    limits: Limits = Field(default_factory=Limits)
    audit_db: str = "data/audit.sqlite"

    def database(self, name: str) -> DatabaseConfig:
        """Return the registered database by name, or raise KeyError with the known names."""
        for db in self.databases:
            if db.name == name:
                return db
        known = ", ".join(d.name for d in self.databases) or "(none)"
        raise KeyError(f"unknown database {name!r}; known databases: {known}")


class Settings(BaseSettings):
    """Secrets and runtime switches, read from the environment / .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_backend: Literal["claude_sdk", "anthropic_api", "gemini"] = "claude_sdk"
    llm_mode: Literal["live", "record", "replay"] = "replay"
    anthropic_api_key: str | None = None  # bring-your-own Anthropic key (anthropic_api backend)
    gemini_api_key: str | None = None
    daily_llm_budget: int = 200
    hints: Literal["on", "off"] = "on"
    # Analyst prompt wording. final_query won the tune experiments (README "What it got wrong").
    analyst_prompt: Literal["baseline", "answer_shape", "final_query"] = "final_query"
    # Model-facing tool wording; see tool_descriptions.py for what changed in each version.
    tool_descriptions: Literal["v1", "v2", "v3"] = "v3"
    allowed_origins: str = ""  # comma-separated CORS origins (empty = deny cross-origin)
    trusted_proxies: str = "127.0.0.1,::1"  # peers whose X-Forwarded-For we trust (nginx host)
    # Public /api/ask caps. Keep the global cap below daily_llm_budget.
    visitor_daily_cap: int = Field(default=10, ge=0)  # questions per visitor (hashed IP) per day
    global_daily_cap: int = Field(default=150, ge=0)  # questions per day across all visitors
    max_question_chars: int = Field(default=2000, ge=1)  # longer questions are rejected


def _resolve(value: str, base: Path) -> str:
    """An absolute path for ``value``, read relative to ``base`` when it is relative."""
    p = Path(value).expanduser()
    return str(p if p.is_absolute() else (base / p).resolve())


def load_config(path: str | Path = "config.yaml") -> AppConfig:
    """Load and validate config.yaml from ``path``.

    Relative database paths and ``audit_db`` are resolved against the config file's own
    directory, not the process's working directory, so an MCP client (Claude Desktop, Cursor)
    that starts the server from elsewhere still finds the files.
    """
    config_file = Path(path).expanduser().resolve()
    data = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
    config = AppConfig(**data)
    base = config_file.parent
    for db in config.databases:
        db.path = _resolve(db.path, base)
    config.audit_db = _resolve(config.audit_db, base)
    return config
