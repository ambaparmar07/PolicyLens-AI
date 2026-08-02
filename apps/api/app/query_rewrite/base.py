from typing import Protocol


class QueryRewriteProvider(Protocol):
    @property
    def model_name(self) -> str: ...

    async def rewrite(self, query: str) -> str: ...
