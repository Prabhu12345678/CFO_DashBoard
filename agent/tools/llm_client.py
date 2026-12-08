#!/usr/bin/env python3
"""
CFO Dashboard - Switchable LLM Client
Supports local LLMs (Ollama / Llama 3.2, vLLM, LM Studio, llama.cpp),
OpenAI-compatible endpoints, Anthropic Claude, or deterministic-only mode.
"""

from dataclasses import dataclass
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional
import requests

logger = logging.getLogger(__name__)

SANDBOX_POLICY_MARKER = "SANDBOX MODE ONLY — WEB SEARCH DISABLED"
CUBE_ANALYST_SANDBOX_GUARDRAIL = (
    f"SYSTEM POLICY ({SANDBOX_POLICY_MARKER}): "
    "Act as an Expert Cube Data Business Analyst well versed in Cube.js semantic query generation "
    "(measures, dimensions, timeDimensions, filters, order, limit). "
    "Run in Sandbox Mode Only using ONLY local Cube.js metadata and deterministic Cube.js results. "
    "Web search, internet browsing, external APIs, and outside tools are DISABLED across all AI flows."
)
_DISALLOWED_TOOL_KEYS = (
    "tools",
    "tool_choice",
    "functions",
    "function_call",
    "web_search",
    "web_search_options",
    "google_search",
)

DEFAULT_MODELS: Dict[str, str] = {
    "ollama": "llama3.2",
    "openai_compatible": "llama3.2",
    "anthropic": "claude-3-5-sonnet-20241022",
    "none": "deterministic",
}

DEFAULT_BASE_URLS: Dict[str, str] = {
    "ollama": "http://host.docker.internal:11434",
    "openai_compatible": "http://host.docker.internal:11434/v1",
    "anthropic": "",
    "none": "",
}

PROVIDER_ALIASES: Dict[str, str] = {
    "auto": "auto",
    "ollama": "ollama",
    "llama": "ollama",
    "llama3.2": "ollama",
    "local": "ollama",
    "openai": "openai_compatible",
    "openai_compatible": "openai_compatible",
    "openai-compatible": "openai_compatible",
    "vllm": "openai_compatible",
    "lmstudio": "openai_compatible",
    "llamacpp": "openai_compatible",
    "llama.cpp": "openai_compatible",
    "anthropic": "anthropic",
    "claude": "anthropic",
    "none": "none",
    "deterministic": "none",
    "off": "none",
}

SUPPORTED_PROVIDERS: List[Dict[str, str]] = [
    {"id": "ollama", "label": "Local Ollama (e.g. Llama 3.2)", "default_model": "llama3.2"},
    {"id": "openai_compatible", "label": "OpenAI-Compatible (vLLM / LM Studio / OpenAI)", "default_model": "llama3.2"},
    {"id": "anthropic", "label": "Anthropic Claude", "default_model": "claude-3-5-sonnet-20241022"},
    {"id": "none", "label": "Deterministic Only (No LLM)", "default_model": "deterministic"},
]


def normalize_provider(raw: Optional[str]) -> str:
    key = (raw or "auto").strip().lower()
    return PROVIDER_ALIASES.get(key, "auto")


@dataclass
class LLMConfig:
    provider: str = "auto"
    model: str = ""
    base_url: str = ""
    api_key: str = ""
    temperature: float = 0.0
    timeout_seconds: float = 600.0
    anthropic_api_key: str = ""
    anthropic_base_url: str = ""
    sandbox_mode: bool = True
    web_search_enabled: bool = False

    def __post_init__(self) -> None:
        # Sandbox-only execution and disabled web search are non-negotiable across all AI agentic flows
        self.sandbox_mode = True
        self.web_search_enabled = False

    def resolved_provider(self) -> str:
        p = normalize_provider(self.provider)
        if p != "auto":
            return p

        # Auto-detect preference: explicit LLM_BASE_URL -> Ollama or OpenAI-compatible -> Anthropic -> none
        url = (self.base_url or "").strip().lower()
        if url:
            return "openai_compatible" if "/v1" in url else "ollama"
        if (self.api_key or "").strip():
            return "openai_compatible"
        anth_key = (self.anthropic_api_key or "").strip()
        if anth_key and anth_key != "your-anthropic-api-key-here":
            return "anthropic"
        return "none"

    def resolved_model(self) -> str:
        if (self.model or "").strip():
            return self.model.strip()
        return DEFAULT_MODELS.get(self.resolved_provider(), "deterministic")

    def resolved_base_url(self) -> str:
        rp = self.resolved_provider()
        if rp == "anthropic":
            raw = (self.base_url or self.anthropic_base_url or "").strip()
        elif (self.base_url or "").strip():
            raw = self.base_url.strip()
        else:
            raw = DEFAULT_BASE_URLS.get(rp, "")

        if raw and os.path.exists("/.dockerenv"):
            raw = raw.replace("://localhost", "://host.docker.internal").replace("://127.0.0.1", "://host.docker.internal")
        return raw

    def resolved_api_key(self) -> str:
        rp = self.resolved_provider()
        if rp == "anthropic":
            return (self.api_key or self.anthropic_api_key or "").strip()
        return (self.api_key or "").strip()

    def is_configured(self) -> bool:
        rp = self.resolved_provider()
        if rp == "none":
            return False
        if rp == "anthropic":
            key = self.resolved_api_key()
            return bool(key) and key != "your-anthropic-api-key-here"
        if rp in ("ollama", "openai_compatible"):
            return bool(self.resolved_base_url())
        return False

    def safe_summary(self) -> Dict[str, Any]:
        rp = self.resolved_provider()
        return {
            "configured_provider": normalize_provider(self.provider),
            "active_provider": rp,
            "model": self.resolved_model(),
            "base_url": self.resolved_base_url(),
            "has_api_key": bool(self.resolved_api_key()),
            "configured": self.is_configured(),
            "temperature": self.temperature,
            "sandbox_mode": True,
            "web_search_enabled": False,
            "agent_role": "Expert Cube Data Business Analyst",
            "supported_providers": SUPPORTED_PROVIDERS,
        }


def post_ollama_chat(url: str, payload: Dict[str, Any], timeout: Any) -> Dict[str, Any]:
    """Post a streaming `/api/chat` request to Ollama and assemble the full message."""
    stream_payload = {**payload, "stream": True}
    resp = requests.post(url, json=stream_payload, timeout=timeout, stream=True)
    resp.raise_for_status()

    chunks: List[str] = []
    done_reason: Optional[str] = None
    saw_lines = False
    for raw_line in resp.iter_lines(decode_unicode=True):
        if not raw_line:
            continue
        saw_lines = True
        line_text = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
        part = json.loads(line_text)
        msg_part = part.get("message") or {}
        if msg_part.get("content"):
            chunks.append(msg_part["content"])
        if part.get("done_reason"):
            done_reason = part["done_reason"]

    if not saw_lines:
        return resp.json()

    result: Dict[str, Any] = {"message": {"content": "".join(chunks)}, "done": True}
    if done_reason is not None:
        result["done_reason"] = done_reason
    return result


class LLMClient:
    """Provider-agnostic LLM inference client supporting local and cloud models."""

    def __init__(self, config: Optional[LLMConfig] = None):
        self.config = config or LLMConfig(
            provider=os.getenv("LLM_PROVIDER", "auto"),
            model=os.getenv("LLM_MODEL", ""),
            base_url=os.getenv("LLM_BASE_URL", ""),
            api_key=os.getenv("LLM_API_KEY", os.getenv("OPENAI_API_KEY", "")),
            temperature=float(os.getenv("LLM_TEMPERATURE", "0.0")),
            timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "45")),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            anthropic_base_url=os.getenv("ANTHROPIC_BASE_URL", ""),
        )

    @property
    def active_provider(self) -> str:
        return self.config.resolved_provider()

    @property
    def is_configured(self) -> bool:
        return self.config.is_configured()

    def provider_summary(self) -> Dict[str, Any]:
        summary = self.config.safe_summary()
        if self.active_provider != "ollama":
            return summary
        try:
            response = requests.get(f"{self.config.resolved_base_url().rstrip('/')}/api/tags", timeout=3)
            response.raise_for_status()
            available = {m.get("name") or m.get("model") for m in response.json().get("models", [])}
        except (requests.RequestException, ValueError, AttributeError, TypeError):
            summary["ollama_status"] = "unreachable"
        else:
            model = self.config.resolved_model()
            tag = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
            summary["ollama_status"] = "ready" if model in available or tag in available else "model_missing"
        return summary

    @staticmethod
    def enforce_sandbox_system_prompt(system_prompt: Optional[str]) -> str:
        """Ensure every AI inference system prompt carries the Expert Cube Analyst + Sandbox/No-Web-Search policy."""
        base = (system_prompt or "").strip()
        if SANDBOX_POLICY_MARKER in base:
            return base
        if not base:
            return CUBE_ANALYST_SANDBOX_GUARDRAIL
        return f"{CUBE_ANALYST_SANDBOX_GUARDRAIL}\n\n{base}"

    @staticmethod
    def _sanitize_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
        """Strip any web search / tool-calling keys so external lookups stay disabled on the wire."""
        for k in _DISALLOWED_TOOL_KEYS:
            payload.pop(k, None)
        return payload

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 500,
        json_mode: bool = False,
        temperature: Optional[float] = None,
    ) -> Optional[str]:
        if not self.is_configured:
            return None

        effective_system = self.enforce_sandbox_system_prompt(system_prompt)
        effective_temp = self.config.temperature if temperature is None else float(temperature)
        rp = self.active_provider
        if rp == "ollama":
            return self._call_ollama(effective_system, user_prompt, max_tokens, json_mode, effective_temp)
        if rp == "openai_compatible":
            return self._call_openai_compatible(effective_system, user_prompt, max_tokens, json_mode, effective_temp)
        if rp == "anthropic":
            return self._call_anthropic(effective_system, user_prompt, max_tokens, effective_temp)
        return None

    def _call_ollama(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
        json_mode: bool,
        temperature: float = 0.0,
    ) -> Optional[str]:
        base = self.config.resolved_base_url().rstrip("/")
        url = f"{base}/api/chat"
        payload: Dict[str, Any] = {
            "model": self.config.resolved_model(),
            "stream": True,
            "keep_alive": "15m",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": 8192,
                "repeat_penalty": 1.15,
            },
        }
        if json_mode:
            payload["format"] = "json"
        self._sanitize_payload(payload)

        ollama_timeout = max(float(self.config.timeout_seconds), 1.0)
        data = post_ollama_chat(url, payload, timeout=(min(5.0, ollama_timeout), ollama_timeout))
        msg = data.get("message") or {}
        text = (msg.get("content") or "").strip()
        return text or None

    def _call_openai_compatible(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
        json_mode: bool,
        temperature: float = 0.0,
    ) -> Optional[str]:
        base = self.config.resolved_base_url().rstrip("/")
        if base.endswith("/chat/completions"):
            url = base
        elif (
            base.endswith("/v1")
            or base.endswith("/openai")
            or "/v1beta/" in base
            or "/v1alpha/" in base
        ):
            url = f"{base}/chat/completions"
        else:
            url = f"{base}/v1/chat/completions"

        headers: Dict[str, str] = {"Content-Type": "application/json"}
        api_key = self.config.resolved_api_key()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        model_name = self.config.resolved_model()
        effective_max_tokens = max_tokens
        is_gemini_openai = (
            "generativelanguage.googleapis.com" in url.lower()
            or "gemini" in model_name.lower()
        )
        if is_gemini_openai:
            # Gemini thinking models count reasoning + output tokens against max_tokens
            effective_max_tokens = max(int(max_tokens), 2048)

        payload: Dict[str, Any] = {
            "model": model_name,
            "temperature": temperature,
            "max_tokens": effective_max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if is_gemini_openai:
            payload["reasoning_effort"] = "low"
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        self._sanitize_payload(payload)

        resp = self._post_with_retry(url, headers=headers, payload=payload)
        if resp.status_code == 400 and (json_mode or "reasoning_effort" in payload):
            # Fallback if a server rejects response_format or reasoning_effort
            payload.pop("response_format", None)
            payload.pop("reasoning_effort", None)
            resp = self._post_with_retry(url, headers=headers, payload=payload)

        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            return None
        msg = choices[0].get("message") or {}
        text = (msg.get("content") or "").strip()
        if not text:
            logger.warning(
                "OpenAI-compatible endpoint returned empty content (model=%s, finish_reason=%s, usage=%s)",
                model_name,
                choices[0].get("finish_reason"),
                data.get("usage"),
            )
        return text or None

    def _post_with_retry(
        self,
        url: str,
        headers: Dict[str, str],
        payload: Dict[str, Any],
        max_retries: int = 2,
    ) -> requests.Response:
        """POST with bounded backoff on transient 429/502/503/504 responses."""
        retry_statuses = {429, 502, 503, 504}
        resp: Optional[requests.Response] = None
        for attempt in range(max_retries + 1):
            resp = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=self.config.timeout_seconds,
            )
            if resp.status_code not in retry_statuses or attempt >= max_retries:
                return resp
            retry_after = resp.headers.get("Retry-After") if hasattr(resp, "headers") and resp.headers else None
            try:
                delay = min(5.0, max(0.5, float(retry_after))) if retry_after else (1.0 * (attempt + 1))
            except (TypeError, ValueError):
                delay = 1.0 * (attempt + 1)
            logger.warning(
                "Transient HTTP %s from %s (attempt %d/%d); retrying in %.1fs",
                resp.status_code,
                url,
                attempt + 1,
                max_retries + 1,
                delay,
            )
            time.sleep(delay)
        assert resp is not None
        return resp

    def _call_anthropic(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int,
        temperature: float = 0.0,
    ) -> Optional[str]:
        import anthropic

        kwargs: Dict[str, Any] = {"api_key": self.config.resolved_api_key(), "max_retries": 0}
        base_url = self.config.resolved_base_url()
        if base_url:
            kwargs["base_url"] = base_url
        client = anthropic.Anthropic(**kwargs)
        msg = client.messages.create(
            model=self.config.resolved_model(),
            max_tokens=max_tokens,
            temperature=temperature,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        blocks = getattr(msg, "content", None) or []
        text_parts = [
            getattr(b, "text", "").strip()
            for b in blocks
            if getattr(b, "type", "text") == "text" and getattr(b, "text", None)
        ]
        if not text_parts:
            text_parts = [getattr(b, "text", "").strip() for b in blocks if getattr(b, "text", None)]
        joined = "\n".join(p for p in text_parts if p).strip()
        return joined or None
