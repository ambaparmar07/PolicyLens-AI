import json
from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import InvalidLLMConfigurationError


@dataclass(frozen=True, slots=True)
class PromptTemplate:
    name: str
    version: str
    purpose: str
    system_prompt: str
    user_template: str
    output_schema: str
    expected_variables: list[str]

    def render(self, **variables: str) -> str:
        missing = set(self.expected_variables) - set(variables)
        if missing:
            raise InvalidLLMConfigurationError(
                f"Prompt variables missing: {', '.join(sorted(missing))}"
            )
        return self.user_template.format(**variables)


class PromptLoader:
    def __init__(self, root: Path | None = None) -> None:
        if root is not None:
            self._root = root
        else:
            candidates = [Path("prompts"), Path("../../prompts")]
            self._root = next((item for item in candidates if item.exists()), candidates[0])

    def load(self, family: str, version: str) -> PromptTemplate:
        path = (self._root / family / f"{version}.yaml").resolve()
        root = self._root.resolve()
        if root not in path.parents:
            raise InvalidLLMConfigurationError("Invalid prompt path")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            return PromptTemplate(**payload)
        except (OSError, json.JSONDecodeError, TypeError) as exception:
            raise InvalidLLMConfigurationError("Prompt configuration is invalid") from exception
