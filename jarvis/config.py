"""Configuration management for JARVIS."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict


def get_app_dir() -> Path:
    """Return persistent user data directory (~/.jarvis)."""
    base = Path(os.environ.get("JARVIS_HOME", Path.home() / ".jarvis"))
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_resource_path(relative_path: str) -> Path:
    """Resolve resource path both in source mode and PyInstaller .exe bundle."""
    import sys

    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative_path
    return Path(__file__).resolve().parent.parent / relative_path


DEFAULT_MODELS: Dict[str, str] = {
    "openai": "gpt-4o",
    "grok": "grok-3",
    "gemini": "gemini-3.5-flash-lite",
    "groq": "openai/gpt-oss-120b",
}

VISION_MODELS: Dict[str, str] = {
    "openai": "gpt-4o",
    "grok": "grok-2-vision-1212",
    "gemini": "gemini-3.5-flash-lite",
    "groq": "qwen/qwen3.8-27b",
}

DEPRECATED_MODEL_MIGRATIONS: Dict[str, str] = {
    "gemini-2.5-flash": "gemini-3.5-flash-lite",
    "llama-3.3-70b-versatile": "openai/gpt-oss-120b",
    "meta-llama/llama-4-scout-17b-16e-instruct": "qwen/qwen3.8-27b",
    "qwen/qwen3.6-27b": "qwen/qwen3.8-27b",
}


@dataclass
class JarvisConfig:
    active_provider: str = "openai"  # openai | grok | gemini | groq
    models: Dict[str, str] = field(default_factory=lambda: dict(DEFAULT_MODELS))
    vision_models: Dict[str, str] = field(default_factory=lambda: dict(VISION_MODELS))
    api_keys: Dict[str, str] = field(
        default_factory=lambda: {
            "openai": "",
            "grok": "",
            "gemini": "",
            "groq": "",
        }
    )
    voice_enabled: bool = True
    voice_name: str = "alba"  # pocket-tts voice or path to .wav for cloning
    stt_enabled: bool = False
    safe_mode: bool = True  # ask/warn on destructive shell commands
    max_agent_steps: int = 15
    auto_fallback: bool = True  # fallback to another configured provider on error

    @classmethod
    def config_path(cls) -> Path:
        return get_app_dir() / "config.json"

    @classmethod
    def load(cls) -> "JarvisConfig":
        path = cls.config_path()
        cfg = cls()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                cfg.active_provider = data.get("active_provider", cfg.active_provider)
                cfg.models.update(data.get("models", {}))
                cfg.vision_models.update(data.get("vision_models", {}))
                cfg.api_keys.update(data.get("api_keys", {}))
                cfg.voice_enabled = data.get("voice_enabled", cfg.voice_enabled)
                cfg.voice_name = data.get("voice_name", cfg.voice_name)
                cfg.stt_enabled = data.get("stt_enabled", cfg.stt_enabled)
                cfg.safe_mode = data.get("safe_mode", cfg.safe_mode)
                cfg.max_agent_steps = data.get("max_agent_steps", cfg.max_agent_steps)
                cfg.auto_fallback = data.get("auto_fallback", cfg.auto_fallback)
                for p, m in list(cfg.models.items()):
                    if m in DEPRECATED_MODEL_MIGRATIONS:
                        cfg.models[p] = DEPRECATED_MODEL_MIGRATIONS[m]
                for p, m in list(cfg.vision_models.items()):
                    if m in DEPRECATED_MODEL_MIGRATIONS:
                        cfg.vision_models[p] = DEPRECATED_MODEL_MIGRATIONS[m]
            except Exception:
                pass

        # Environment variables override empty keys
        env_map = {
            "openai": "OPENAI_API_KEY",
            "grok": "XAI_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "groq": "GROQ_API_KEY",
        }
        for provider, env_var in env_map.items():
            if not cfg.api_keys.get(provider) and os.environ.get(env_var):
                cfg.api_keys[provider] = os.environ[env_var]
        return cfg

    def save(self) -> None:
        path = self.config_path()
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    def get_key(self, provider: str) -> str:
        raw = (self.api_keys.get(provider) or "").strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
            raw = raw[1:-1].strip()
        if raw.lower().startswith("bearer "):
            raw = raw[7:].strip()
        return raw

    def configured_providers(self) -> list[str]:
        return [p for p in ("openai", "grok", "gemini", "groq") if self.get_key(p)]
