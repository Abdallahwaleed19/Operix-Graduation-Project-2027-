"""
providers/llm_provider.py
Unified LLM provider interface supporting OpenAI Cloud, Ollama Local, and Mock mode.
"""
from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from typing import Any, List, Optional

import httpx

from ..config.settings import get_settings

logger = logging.getLogger("LLMProvider")


class ChatMessage:
    """Standard chat message."""

    def __init__(self, role: str, content: str) -> None:
        self.role = role
        self.content = content

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


class LLMProviderBase(ABC):
    """Abstract base class for Large Language Model generation."""

    @abstractmethod
    def generate(self, messages: List[ChatMessage], temperature: float = 0.0) -> str:
        """Generate grounded response given conversational messages."""
        pass

    @property
    @abstractmethod
    def model_name(self) -> str:
        pass

    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass


class MockLLMProvider(LLMProviderBase):
    """
    Deterministic Mock LLM for automated tests and offline CI.
    Generates grounded answers reflecting retrieved context and enforces safety rules.
    """

    def __init__(self, model_name: str = "mock-gpt-safety-v1") -> None:
        self._model_name = model_name

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def provider_name(self) -> str:
        return "mock"

    def generate(self, messages: List[ChatMessage], temperature: float = 0.0) -> str:
        user_prompt = ""
        for m in reversed(messages):
            if m.role == "user":
                user_prompt = m.content
                break

        # Check if verified context block exists and has content
        has_context = "--- BEGIN VERIFIED RETRIEVED CONTEXT ---" in user_prompt
        has_empty_marker = "NO VERIFIED RECORDS RETRIEVED" in user_prompt

        is_arabic = any("\u0600" <= c <= "\u06FF" for c in user_prompt)

        # If insufficient evidence
        if not has_context or has_empty_marker:
            if is_arabic:
                return "بناءً على السجلات المتوفرة في نظام Operix، لا توجد معلومات كافية للإجابة عن هذا السؤال."
            return "Based on the available Operix records, there is insufficient information to answer this question."

        # Extract source titles for grounding citation
        sources = []
        for line in user_prompt.split("\n"):
            if line.startswith("[Source "):
                sources.append(line.split("|")[0].strip("[] "))

        citation_tag = f" [المصدر: {', '.join(sources)}]" if is_arabic else f" [Source: {', '.join(sources)}]"

        if is_arabic:
            return f"بناءً على سجلات وقواعد السلامة الموثقة في المصنع، تم استخراج البيانات المطابقة بنجاح وفق الضوابط المعتمدة.{citation_tag}"
        return f"Based on verified Operix industrial records, the relevant safety protocols and operational metrics have been identified.{citation_tag}"


class OpenAILLMProvider(LLMProviderBase):
    """OpenAI Chat Completion provider."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key or settings.openai_api_key
        if not self._api_key:
            raise ValueError("OpenAI API key missing. Set OPENAI_API_KEY in .env.")
        self._model = model_name or settings.openai_chat_model
        self._timeout = timeout or settings.openai_timeout_seconds

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def provider_name(self) -> str:
        return "openai"

    def generate(self, messages: List[ChatMessage], temperature: float = 0.0) -> str:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._model,
            "messages": [m.to_dict() for m in messages],
            "temperature": temperature,
        }

        import time
        last_exc: Optional[Exception] = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    resp = client.post(url, headers=headers, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        return data["choices"][0]["message"]["content"].strip()
                    if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                        time.sleep(0.75 * (2 ** attempt))
                        continue
                    raise RuntimeError(f"OpenAI Chat API failed [{resp.status_code}]: {resp.text[:300]}")
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(0.75 * (2 ** attempt))
                    continue
                raise RuntimeError(f"OpenAI Chat API network error: {exc}") from exc
        raise RuntimeError(f"OpenAI Chat API failed after retries: {last_exc}")


class OllamaLLMProvider(LLMProviderBase):
    """Ollama Local Chat Completion provider."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> None:
        settings = get_settings()
        self._base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self._model = model_name or settings.ollama_chat_model
        self._timeout = timeout or settings.ollama_timeout_seconds

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def provider_name(self) -> str:
        return "ollama"

    def generate(self, messages: List[ChatMessage], temperature: float = 0.0) -> str:
        url = f"{self._base_url}/api/chat"
        payload = {
            "model": self._model,
            "messages": [m.to_dict() for m in messages],
            "stream": False,
            "options": {"temperature": temperature},
        }

        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(url, json=payload)
            if resp.status_code != 200:
                raise RuntimeError(f"Ollama chat generation failed [{resp.status_code}]: {resp.text}")
            data = resp.json()
            return data["message"]["content"].strip()


class GroqLLMProvider(LLMProviderBase):
    """Groq Cloud Chat Completion provider (OpenAI-compatible API)."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key or settings.groq_api_key
        if not self._api_key:
            raise ValueError("Groq API key missing. Set GROQ_API_KEY in environment.")
        self._model = model_name or settings.groq_chat_model
        self._timeout = timeout or settings.openai_timeout_seconds

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def provider_name(self) -> str:
        return "groq"

    def generate(self, messages: List[ChatMessage], temperature: float = 0.0) -> str:
        import time
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        candidate_models: List[str] = []
        for m in (self._model, "llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
            if m and m not in candidate_models:
                candidate_models.append(m)

        last_err: Optional[str] = None
        for model_candidate in candidate_models:
            payload = {
                "model": model_candidate,
                "messages": [m.to_dict() for m in messages],
                "temperature": temperature,
            }
            for attempt in range(2):
                try:
                    with httpx.Client(timeout=self._timeout) as client:
                        resp = client.post(url, headers=headers, json=payload)
                        if resp.status_code == 200:
                            data = resp.json()
                            self._model = model_candidate
                            return data["choices"][0]["message"]["content"].strip()
                        last_err = f"Groq Chat API [{model_candidate}] failed [{resp.status_code}]: {resp.text[:250]}"
                        if resp.status_code in (400, 404):
                            # Model deprecated/invalid — immediately try next fallback model
                            logger.warning("%s — switching to fallback Groq model.", last_err)
                            break
                        if resp.status_code in (429, 500, 502, 503, 504) and attempt < 1:
                            time.sleep(0.75)
                            continue
                        break
                except httpx.RequestError as exc:
                    last_err = f"Groq Chat API network error: {exc}"
                    if attempt < 1:
                        time.sleep(0.75)
                        continue
        raise RuntimeError(last_err or "Groq Chat API failed.")


def get_llm_provider(name: Optional[str] = None) -> LLMProviderBase:
    """Factory creating configured LLM provider instance."""
    import os

    provider_type = (name or get_settings().llm_provider).lower()
    if provider_type == "openai":
        try:
            return OpenAILLMProvider()
        except ValueError:
            if os.getenv("GROQ_API_KEY", "").strip():
                logger.info("OPENAI_API_KEY missing; using configured GROQ_API_KEY with GroqLLMProvider.")
                return GroqLLMProvider()
            if os.getenv("APP_ENV", "").strip().lower() == "production":
                raise
            logger.warning("OPENAI_API_KEY not configured. Falling back to MockLLMProvider for offline/dev operation.")
            return MockLLMProvider()
    elif provider_type == "groq":
        return GroqLLMProvider()
    elif provider_type == "ollama":
        return OllamaLLMProvider()
    elif provider_type == "mock":
        return MockLLMProvider()
    else:
        raise ValueError(f"Unknown LLM provider: {provider_type}. Expected 'openai', 'groq', 'ollama', or 'mock'.")
