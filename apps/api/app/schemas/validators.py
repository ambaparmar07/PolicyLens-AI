import re

from pydantic_core import PydanticCustomError

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def validate_slug(value: str | None) -> str | None:
    if value is None:
        return value
    normalized = value.strip()
    if not SLUG_PATTERN.fullmatch(normalized):
        raise PydanticCustomError(
            "invalid_slug",
            "Slug must contain lowercase letters, numbers, and single hyphens only",
        )
    return normalized


def validate_non_blank(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise PydanticCustomError("blank_value", "Value must not be blank")
    return normalized


def validate_required_update(value: str | None) -> str:
    if value is None:
        raise PydanticCustomError("required_value", "Value must not be null")
    return validate_non_blank(value)


def validate_filename(value: str | None) -> str:
    if value is None:
        raise PydanticCustomError("required_value", "Filename must not be null")
    normalized = validate_non_blank(value)
    if "/" in normalized or "\\" in normalized or normalized in {".", ".."}:
        raise PydanticCustomError(
            "invalid_filename",
            "Filename must not contain path separators",
        )
    return normalized
