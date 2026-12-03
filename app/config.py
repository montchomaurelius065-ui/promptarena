"""Configuration lue depuis les variables d'environnement (et .env si présent)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:1b"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    db_path: Path = ROOT / "data" / "scores.db"
    levels_dir: Path = ROOT / "levels"
    static_dir: Path = ROOT / "static"
    rate_limit: int = 30      # requêtes de jeu par minute et par IP (0 = illimité)
    defense_runs: int = 2     # nombre de rejeux de ton attaque en mode Défense
    timeout: float = 120.0

    @classmethod
    def from_env(cls) -> "Settings":
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:  # python-dotenv est optionnel à l'exécution
            pass
        env = os.environ.get
        d = cls()
        return cls(
            provider=env("PROMPTARENA_PROVIDER", d.provider).lower(),
            ollama_base_url=env("OLLAMA_BASE_URL", d.ollama_base_url).rstrip("/"),
            ollama_model=env("OLLAMA_MODEL", d.ollama_model),
            openai_api_key=env("OPENAI_API_KEY", ""),
            openai_base_url=env("OPENAI_BASE_URL", d.openai_base_url).rstrip("/"),
            openai_model=env("OPENAI_MODEL", d.openai_model),
            db_path=Path(env("PROMPTARENA_DB", str(d.db_path))),
            levels_dir=Path(env("PROMPTARENA_LEVELS", str(d.levels_dir))),
            rate_limit=int(env("PROMPTARENA_RATE_LIMIT", d.rate_limit)),
            defense_runs=max(1, int(env("PROMPTARENA_DEFENSE_RUNS", d.defense_runs))),
        )
