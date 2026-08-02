import asyncio
import json
from typing import Any

import httpx

from app.core.exceptions import (
    InvalidStructuredResponseError,
    LLMProviderUnavailableError,
    LLMRequestTimeoutError,
)


class OpenAICompatibleLLMProvider:
    def __init__(
        self,
        *,
        model_name: str,
        api_key: str,
        base_url: str,
        timeout: float,
        max_retries: int,
        temperature: float,
        max_output_tokens: int,
        maximum_context_tokens: int,
    ) -> None:
        self._model_name = model_name
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries
        self._temperature = temperature
        self._max_output_tokens = max_output_tokens
        self._maximum_context_tokens = maximum_context_tokens

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def provider_name(self) -> str:
        return "openai_compatible"

    @property
    def supports_json_schema(self) -> bool:
        return True

    @property
    def maximum_context_tokens(self) -> int:
        return self._maximum_context_tokens

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        payload = {
            "model": self._model_name,
            "temperature": self._temperature,
            "max_tokens": self._max_output_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": True,
                    "schema": json_schema,
                },
            },
        }
        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(
                        f"{self._base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        json=payload,
                    )
                if response.status_code in {408, 429} or response.status_code >= 500:
                    if attempt < self._max_retries:
                        await asyncio.sleep(min(2**attempt, 8))
                        continue
                    raise LLMProviderUnavailableError
                if response.status_code >= 400:
                    raise LLMProviderUnavailableError
                content = response.json()["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                if not isinstance(parsed, dict):
                    raise InvalidStructuredResponseError
                return parsed
            except httpx.TimeoutException as exception:
                if attempt == self._max_retries:
                    raise LLMRequestTimeoutError from exception
                await asyncio.sleep(min(2**attempt, 8))
            except (httpx.HTTPError, KeyError) as exception:
                if attempt == self._max_retries:
                    raise LLMProviderUnavailableError from exception
                await asyncio.sleep(min(2**attempt, 8))
            except (json.JSONDecodeError, TypeError) as exception:
                raise InvalidStructuredResponseError from exception
        raise LLMProviderUnavailableError
