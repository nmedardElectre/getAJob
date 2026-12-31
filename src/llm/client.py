import logging
import random
import re
import time
from typing import TypeVar
from pydantic import BaseModel
from google import genai
from google.genai import errors, types

logger = logging.getLogger("job_tracker")

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_RETRY_DELAY_RE = re.compile(r"retry in (\d+(?:\.\d+)?)s", re.IGNORECASE)


class StructuredLlmClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        max_retries: int = 4,
        base_backoff_seconds: float = 2.0,
        min_interval_seconds: float = 4.0,
    ) -> None:
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self.min_interval_seconds = min_interval_seconds
        self._last_request_at: float | None = None

    def _throttle(self) -> None:
        if self._last_request_at is None or self.min_interval_seconds <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        remaining = self.min_interval_seconds - elapsed
        if remaining > 0:
            time.sleep(remaining)

    def _compute_delay(self, attempt: int, exc: Exception) -> float:
        match = _RETRY_DELAY_RE.search(str(exc))
        if match:
            return float(match.group(1)) + 1.0
        jitter = random.uniform(0.0, 1.0)
        return self.base_backoff_seconds * (2 ** attempt) + jitter

    @staticmethod
    def _is_retryable(exc: Exception) -> bool:
        if isinstance(exc, errors.APIError):
            code = getattr(exc, "code", None)
            if code == 429 and "PerDay" in str(exc):
                return False
            return code in _RETRYABLE_STATUS_CODES
        if isinstance(exc, (ConnectionError, TimeoutError)):
            return True
        return type(exc).__module__.startswith(("httpx", "httpcore"))

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[SchemaT],
    ) -> SchemaT:
        for attempt in range(self.max_retries + 1):
            self._throttle()
            self._last_request_at = time.monotonic()
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        response_mime_type="application/json",
                        response_schema=schema,
                    ),
                )
                if response.parsed is not None:
                    return schema.model_validate(response.parsed)
                if response.text:
                    return schema.model_validate_json(response.text)
                raise RuntimeError("Réponse vide du modèle LLM.")
            except Exception as exc:
                if attempt >= self.max_retries or not self._is_retryable(exc):
                    raise
                delay = self._compute_delay(attempt, exc)
                logger.warning(
                    "Erreur LLM transitoire (%s). Nouvelle tentative %d/%d dans %.1fs.",
                    type(exc).__name__,
                    attempt + 1,
                    self.max_retries,
                    delay,
                )
                time.sleep(delay)

        raise RuntimeError("Échec inattendu lors de l'appel LLM.")

    def generate_text(self, system_prompt: str, user_prompt: str, use_search: bool = False) -> str:
        """Texte libre. Avec use_search=True, Gemini s'appuie sur Google Search."""
        tools = [types.Tool(google_search=types.GoogleSearch())] if use_search else None
        for attempt in range(self.max_retries + 1):
            self._throttle()
            self._last_request_at = time.monotonic()
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(system_instruction=system_prompt, tools=tools, thinking_config= types.ThinkingConfig(thinking_level=types.ThinkingLevel.MEDIUM)),
                )
                if not response.text:
                    raise RuntimeError("Réponse vide du modèle LLM.")
                return response.text.strip()
            except Exception as exc:
                if attempt >= self.max_retries or not self._is_retryable(exc):
                    raise
                delay = self._compute_delay(attempt, exc)
                logger.warning(
                    "Erreur LLM transitoire (%s). Nouvelle tentative %d/%d dans %.1fs.",
                    type(exc).__name__,
                    attempt + 1,
                    self.max_retries,
                    delay,
                )
                time.sleep(delay)

        raise RuntimeError("Échec inattendu lors de l'appel LLM.")