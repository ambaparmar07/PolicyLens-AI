import re
import unicodedata

CONTROL_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SPACE_PATTERN = re.compile(r"[^\S\r\n]+")
BLANK_LINES_PATTERN = re.compile(r"\n{3,}")
WRAPPED_LINE_PATTERN = re.compile(r"(?<![.!?:;])\n(?=[a-z0-9])")


def normalize_text(value: str, *, unwrap_lines: bool = False) -> str:
    value = value.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    value = unicodedata.normalize("NFC", CONTROL_PATTERN.sub("", value))
    value = "\n".join(SPACE_PATTERN.sub(" ", line).strip() for line in value.splitlines())
    if unwrap_lines:
        value = WRAPPED_LINE_PATTERN.sub(" ", value)
    return BLANK_LINES_PATTERN.sub("\n\n", value).strip()


def split_paragraphs(value: str) -> list[str]:
    return [paragraph.strip() for paragraph in re.split(r"\n\s*\n", value) if paragraph.strip()]
