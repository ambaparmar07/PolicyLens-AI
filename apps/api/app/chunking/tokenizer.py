import re
from typing import Protocol

TOKEN_PATTERN = re.compile(r"\w+(?:['’-]\w+)*|[^\w\s]", re.UNICODE)


class TokenCounter(Protocol):
    def count(self, text: str) -> int: ...
    def tokens(self, text: str) -> list[str]: ...


class RegexTokenCounter:
    def tokens(self, text: str) -> list[str]:
        return TOKEN_PATTERN.findall(text)

    def count(self, text: str) -> int:
        return len(self.tokens(text))
