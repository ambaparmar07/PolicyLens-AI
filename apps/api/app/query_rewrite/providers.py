import asyncio
import re

import httpx


class NoOpQueryRewriter:
    model_name = "none"

    async def rewrite(self, query: str) -> str:
        return query


class RuleBasedQueryRewriter:
    model_name = "policylens-rules-v1"
    _filler = re.compile(
        r"\b(?:can you|could you|please|tell me|i would like to know|what are the rules for)\b",
        re.IGNORECASE,
    )

    async def rewrite(self, query: str) -> str:
        rewritten = self._filler.sub(" ", query)
        rewritten = re.sub(r"\bvacation\b", "annual leave", rewritten, flags=re.IGNORECASE)
        rewritten = re.sub(r"\bworkers?\b", "employees", rewritten, flags=re.IGNORECASE)
        return " ".join(rewritten.split()).strip(" ?.")


class OpenAICompatibleQueryRewriter:
    def __init__(
        self,
        *,
        model_name: str,
        api_key: str,
        base_url: str,
        timeout: float,
        max_retries: int,
        prompt: str,
    ) -> None:
        self._model_name = model_name
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries
        self._prompt = prompt

    @property
    def model_name(self) -> str:
        return self._model_name

    async def rewrite(self, query: str) -> str:
        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(
                        f"{self._base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        json={
                            "model": self._model_name,
                            "temperature": 0,
                            "messages": [
                                {"role": "system", "content": self._prompt},
                                {"role": "user", "content": query},
                            ],
                        },
                    )
                response.raise_for_status()
                return str(response.json()["choices"][0]["message"]["content"]).strip()
            except (httpx.HTTPError, KeyError, TypeError, ValueError):
                if attempt == self._max_retries:
                    raise
                await asyncio.sleep(min(2**attempt, 8))
        return query
