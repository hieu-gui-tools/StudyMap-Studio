"""Optional AI Provider Adapters (OpenAI-compatible, Gemini, Claude, Ollama) via httpx."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from study_map_studio.core.exceptions import ValidationError


@dataclass(slots=True)
class AIProviderConfig:
    provider: str = "none"  # none | openai | gemini | claude | ollama
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    timeout_seconds: float = 60.0

    def is_configured(self) -> bool:
        if self.provider == "none":
            return False
        if self.provider == "ollama":
            return bool((self.base_url or "http://localhost:11434").strip() and self.model.strip())
        return bool(self.api_key.strip())


def build_provider_request(
    cfg: AIProviderConfig, prompt: str
) -> tuple[str, dict[str, str], dict]:
    """Build (url, headers, json_body) cleanly for the selected optional AI provider."""
    provider = cfg.provider.lower().strip()
    if provider == "openai":
        base = (cfg.base_url or "https://api.openai.com/v1").rstrip("/")
        url = f"{base}/chat/completions"
        headers = {
            "Authorization": f"Bearer {cfg.api_key.strip()}",
            "Content-Type": "application/json",
        }
        body = {
            "model": cfg.model.strip() or "gpt-4o-mini",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        }
        return url, headers, body

    if provider == "gemini":
        model = cfg.model.strip() or "gemini-2.5-flash"
        base = (cfg.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        url = f"{base}/models/{model}:generateContent?key={cfg.api_key.strip()}"
        headers = {"Content-Type": "application/json"}
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2},
        }
        return url, headers, body

    if provider == "claude":
        base = (cfg.base_url or "https://api.anthropic.com/v1").rstrip("/")
        url = f"{base}/messages"
        headers = {
            "x-api-key": cfg.api_key.strip(),
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        body = {
            "model": cfg.model.strip() or "claude-3-5-sonnet-latest",
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}],
        }
        return url, headers, body

    if provider == "ollama":
        base = (cfg.base_url or "http://localhost:11434").rstrip("/")
        url = f"{base}/api/generate"
        headers = {"Content-Type": "application/json"}
        body = {
            "model": cfg.model.strip() or "llama3.1",
            "prompt": prompt,
            "stream": False,
        }
        return url, headers, body

    raise ValidationError("Chưa bật AI Provider. Bạn vẫn có thể Copy Prompt dùng miễn phí ngoài AI bất kỳ.")


def extract_provider_response_text(provider: str, payload: dict) -> str:
    p = provider.lower().strip()
    if p == "openai":
        return str(payload["choices"][0]["message"]["content"])
    if p == "gemini":
        return str(payload["candidates"][0]["content"]["parts"][0]["text"])
    if p == "claude":
        return str(payload["content"][0]["text"])
    if p == "ollama":
        return str(payload["response"])
    raise ValidationError(f"Provider không hỗ trợ: {provider}")


def invoke_ai_provider(
    cfg: AIProviderConfig,
    prompt: str,
    *,
    client: httpx.Client | None = None,
) -> str:
    """Synchronously invoke optional AI provider (call from BackgroundWorker, not UI thread)."""
    if not cfg.is_configured():
        raise ValidationError("Chưa cấu hình đầy đủ thông tin AI API trong Cài đặt.")
    url, headers, body = build_provider_request(cfg, prompt)
    if client is not None:
        resp = client.post(url, headers=headers, json=body, timeout=cfg.timeout_seconds)
        resp.raise_for_status()
        return extract_provider_response_text(cfg.provider, resp.json())

    with httpx.Client(timeout=cfg.timeout_seconds) as cli:
        resp = cli.post(url, headers=headers, json=body)
        resp.raise_for_status()
        return extract_provider_response_text(cfg.provider, resp.json())
