"""Unified LLM Router for OpenAI, Grok (xAI), Gemini (Google), and Groq."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from jarvis.config import JarvisConfig

PROVIDER_ENDPOINTS: Dict[str, str] = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "grok": "https://api.x.ai/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
}


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: Dict[str, Any]


@dataclass
class LLMResponse:
    content: str
    provider: str
    model: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    raw: Optional[Dict[str, Any]] = None


KEY_HINTS: Dict[str, tuple[str, str]] = {
    "openai": ("sk-", "OpenAI (https://platform.openai.com/api-keys)"),
    "grok": ("xai-", "Grok/xAI (https://console.x.ai)"),
    "gemini": ("AIza", "Gemini (https://aistudio.google.com/apikey)"),
    "groq": ("gsk_", "Groq (https://console.groq.com/keys)"),
}


def detect_key_mismatch(provider: str, api_key: str) -> Optional[str]:
    """Return a helpful hint if the key looks like it belongs to a different provider."""
    for other, (prefix, label) in KEY_HINTS.items():
        if other != provider and api_key.startswith(prefix):
            return (
                f"This looks like a {label} key placed in the '{provider}' box! "
                f"Move it to '{other}' in API Keys & Voice."
            )
    return None


class LLMRouter:
    """Routes chat + vision + tool-calling requests across OpenAI, Grok, Gemini, and Groq."""

    def __init__(self, config: JarvisConfig, timeout: float = 90.0) -> None:
        self.config = config
        self.timeout = timeout

    def _build_provider_order(self, preferred: Optional[str] = None) -> List[str]:
        first = preferred or self.config.active_provider
        order = [first]
        if self.config.auto_fallback:
            for p in ("openai", "gemini", "grok", "groq"):
                if p not in order:
                    order.append(p)
        return [p for p in order if self.config.get_key(p)]

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        provider: Optional[str] = None,
        require_vision: bool = False,
        temperature: float = 0.3,
    ) -> LLMResponse:
        candidates = self._build_provider_order(provider)
        if not candidates:
            raise RuntimeError(
                "No LLM API keys configured. Open Settings or set OPENAI_API_KEY, "
                "XAI_API_KEY, GEMINI_API_KEY, or GROQ_API_KEY."
            )

        errors: List[str] = []
        for prov in candidates:
            model = (
                self.config.vision_models.get(prov)
                if require_vision
                else self.config.models.get(prov)
            )
            if not model:
                continue
            key = self.config.get_key(prov)
            try:
                return self._call_provider(prov, model, messages, tools, temperature)
            except Exception as exc:
                err_msg = str(exc)
                hint = detect_key_mismatch(prov, key)
                if hint:
                    err_msg = f"{err_msg}\n  Hint: {hint}"
                errors.append(err_msg)
                if not self.config.auto_fallback:
                    raise RuntimeError(err_msg) from exc

        joined = "\n- ".join(errors)
        raise RuntimeError(f"All configured LLM providers failed:\n- {joined}")

    def test_provider(self, provider: str) -> tuple[bool, str]:
        """Verify a single provider's API key with a minimal request."""
        key = self.config.get_key(provider)
        if not key:
            return False, "No key entered."
        hint = detect_key_mismatch(provider, key)
        if hint:
            return False, hint
        model = self.config.models.get(provider, "")
        try:
            self._call_provider(
                provider,
                model,
                [{"role": "user", "content": "Reply with OK"}],
                tools=None,
                temperature=0.0,
            )
            return True, f"Connected ({model})"
        except Exception as exc:
            return False, str(exc)

    def _call_provider(
        self,
        provider: str,
        model: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
        temperature: float,
    ) -> LLMResponse:
        url = PROVIDER_ENDPOINTS[provider]
        api_key = self.config.get_key(provider)
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                raise RuntimeError(
                    f"[{provider}/{model}] HTTP {resp.status_code}: {resp.text[:400]}"
                )
            data = resp.json()

        choice = data["choices"][0]
        msg = choice.get("message", {})
        content = msg.get("content") or ""
        parsed_calls: List[ToolCall] = []

        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function", {})
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    args = {"_raw": raw_args}
            else:
                args = raw_args or {}
            parsed_calls.append(
                ToolCall(
                    id=tc.get("id") or f"call_{len(parsed_calls)}",
                    name=fn.get("name", ""),
                    arguments=args,
                )
            )

        return LLMResponse(
            content=content,
            provider=provider,
            model=model,
            tool_calls=parsed_calls,
            raw=data,
        )
