"""LLM client: Azure OpenAI (enterprise default), OpenAI API, or offline.

The same OpenAI Python SDK serves both Azure OpenAI and OpenAI, so switching provider is
configuration only. In 'offline' mode no network call is made and the Copilot falls back to
template drafting and local (LSA) embeddings – useful for demos without an API key.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from .config import Settings


@dataclass
class ChatResult:
    text: str
    latency_ms: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""


class LLMClient:
    def __init__(self, settings: Settings):
        self.s = settings
        self._client = None
        if settings.provider == "azure":
            from openai import AzureOpenAI
            self._client = AzureOpenAI(azure_endpoint=settings.azure_endpoint,
                                       api_key=settings.azure_api_key,
                                       api_version=settings.azure_api_version,
                                       timeout=30, max_retries=2)
            self._chat_model = settings.azure_chat_deployment
            self._embed_model = settings.azure_embed_deployment
        elif settings.provider == "openai":
            from openai import OpenAI
            self._client = OpenAI(api_key=settings.openai_api_key, timeout=30, max_retries=2)
            self._chat_model = settings.chat_model
            self._embed_model = settings.embed_model

    @property
    def available(self) -> bool:
        return self._client is not None

    def chat(self, messages: list[dict], json_mode: bool = False, max_tokens: int = 700) -> ChatResult:
        if not self.available:
            raise RuntimeError("LLM not configured (offline mode)")
        t0 = time.perf_counter()
        kwargs = dict(model=self._chat_model, messages=messages, temperature=self.s.temperature,
                      max_tokens=max_tokens)
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = self._client.chat.completions.create(**kwargs)
        usage = resp.usage
        return ChatResult(text=resp.choices[0].message.content or "",
                          latency_ms=int((time.perf_counter() - t0) * 1000),
                          prompt_tokens=getattr(usage, "prompt_tokens", 0),
                          completion_tokens=getattr(usage, "completion_tokens", 0),
                          model=self._chat_model)

    def embed(self, texts: list[str], batch: int = 128) -> np.ndarray:
        if not self.available:
            raise RuntimeError("LLM not configured (offline mode)")
        out = []
        for i in range(0, len(texts), batch):
            resp = self._client.embeddings.create(model=self._embed_model, input=texts[i:i + batch])
            out.extend(d.embedding for d in resp.data)
        v = np.asarray(out, dtype=np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True).clip(min=1e-9)
