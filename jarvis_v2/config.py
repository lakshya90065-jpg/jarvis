"""Extended configuration for JARVIS v2 (adds Gmail & messaging accounts)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from jarvis.config import JarvisConfig, get_app_dir


@dataclass
class JarvisV2Config(JarvisConfig):
    gmail_address: str = ""
    gmail_app_password: str = ""
    youtube_api_key: str = ""
    youtube_channel_id: str = ""
    youtube_access_token: str = ""
    bridge_enabled: bool = False
    bridge_port: int = 8765
    bridge_token: str = ""
    default_country_code: str = "+91"
    auto_fix_max_attempts: int = 5
    auto_install_packages: bool = True

    @classmethod
    def config_path(cls) -> Path:
        return get_app_dir() / "config_v2.json"

    @classmethod
    def load(cls) -> "JarvisV2Config":
        # Start from v1 config if v2 config doesn't exist yet so user keeps their API keys!
        v1 = JarvisConfig.load()
        cfg = cls(
            active_provider=v1.active_provider,
            models=dict(v1.models),
            vision_models=dict(v1.vision_models),
            api_keys=dict(v1.api_keys),
            voice_enabled=v1.voice_enabled,
            voice_name=v1.voice_name,
            stt_enabled=v1.stt_enabled,
            safe_mode=v1.safe_mode,
            max_agent_steps=v1.max_agent_steps,
            auto_fallback=v1.auto_fallback,
        )
        path = cls.config_path()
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
                cfg.gmail_address = data.get("gmail_address", cfg.gmail_address)
                cfg.gmail_app_password = data.get("gmail_app_password", cfg.gmail_app_password)
                cfg.youtube_api_key = data.get("youtube_api_key", cfg.youtube_api_key)
                cfg.youtube_channel_id = data.get("youtube_channel_id", cfg.youtube_channel_id)
                cfg.youtube_access_token = data.get("youtube_access_token", cfg.youtube_access_token)
                cfg.bridge_enabled = bool(data.get("bridge_enabled", cfg.bridge_enabled))
                cfg.bridge_port = int(data.get("bridge_port", cfg.bridge_port))
                cfg.bridge_token = data.get("bridge_token", cfg.bridge_token)
                cfg.default_country_code = data.get("default_country_code", cfg.default_country_code)
                cfg.auto_fix_max_attempts = int(data.get("auto_fix_max_attempts", cfg.auto_fix_max_attempts))
                cfg.auto_install_packages = bool(data.get("auto_install_packages", cfg.auto_install_packages))
            except Exception:
                pass

        if not cfg.bridge_token:
            import secrets

            cfg.bridge_token = secrets.token_hex(8)
        if not cfg.gmail_address and os.environ.get("JARVIS_GMAIL_ADDRESS"):
            cfg.gmail_address = os.environ["JARVIS_GMAIL_ADDRESS"]
        if not cfg.gmail_app_password and os.environ.get("JARVIS_GMAIL_APP_PASSWORD"):
            cfg.gmail_app_password = os.environ["JARVIS_GMAIL_APP_PASSWORD"]
        if not cfg.youtube_api_key and os.environ.get("YOUTUBE_API_KEY"):
            cfg.youtube_api_key = os.environ["YOUTUBE_API_KEY"]
        if not cfg.youtube_channel_id and os.environ.get("YOUTUBE_CHANNEL_ID"):
            cfg.youtube_channel_id = os.environ["YOUTUBE_CHANNEL_ID"]
        if not cfg.youtube_access_token and os.environ.get("YOUTUBE_ACCESS_TOKEN"):
            cfg.youtube_access_token = os.environ["YOUTUBE_ACCESS_TOKEN"]
        return cfg

    def save(self) -> None:
        self.config_path().write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
