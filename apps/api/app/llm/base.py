from typing import Any, Protocol


class LLMProvider(Protocol):
    @property
    def model_name(self) -> str: ...

    @property
    def provider_name(self) -> str: ...

    @property
    def supports_json_schema(self) -> bool: ...

    @property
    def maximum_context_tokens(self) -> int: ...

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        json_schema: dict[str, Any],
    ) -> dict[str, Any]: ...
