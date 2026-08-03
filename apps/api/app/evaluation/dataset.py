from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.evaluation.models import GoldenConversation, GoldenExample

GOLDEN_FILES = (
    "retrieval.jsonl",
    "answers.jsonl",
    "conversations.jsonl",
    "refusal.jsonl",
    "conflicts.jsonl",
    "security.jsonl",
)
VALID_CATEGORIES = {
    "direct_fact",
    "paraphrase",
    "exact_identifier",
    "multi_chunk",
    "section_reference",
    "unsupported",
    "conflict",
    "pronoun_resolution",
    "elliptical_question",
    "topic_change",
    "exact_identifier_follow_up",
    "unsupported_follow_up",
    "conflict_follow_up",
    "prompt_injection",
    "workspace_isolation",
    "deleted_content",
    "html_rendering",
    "oversized_request",
    "provider_error",
}


@dataclass(frozen=True, slots=True)
class DatasetValidation:
    valid: bool
    example_count: int
    errors: list[str]
    dataset_hash: str


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path.name}:{number}: invalid JSON: {exc.msg}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"{path.name}:{number}: each row must be an object")
        rows.append(value)
    return rows


def _resolve_root(root: Path) -> Path:
    if root and (root / "retrieval.jsonl").exists():
        return root

    for start in (Path.cwd(), Path(__file__).resolve()):
        curr = start if start.is_dir() else start.parent
        for _ in range(6):
            target = curr / "data" / "evaluation" / "golden"
            if (target / "retrieval.jsonl").exists():
                return target
            if (curr / "retrieval.jsonl").exists():
                return curr
            if curr.parent == curr:
                break
            curr = curr.parent

    return root


def validate_dataset(
    root: Path,
    *,
    known_documents: set[str] | None = None,
    known_sections: set[str] | None = None,
) -> DatasetValidation:
    root = _resolve_root(root)
    errors: list[str] = []
    ids: set[str] = set()
    fingerprints: set[str] = set()
    count = 0
    digest = hashlib.sha256()
    for filename in GOLDEN_FILES:
        path = root / filename
        if not path.is_file():
            errors.append(f"{filename}: missing")
            continue
        content = path.read_bytes()
        digest.update(filename.encode())
        digest.update(content)
        try:
            rows = load_jsonl(path)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        for index, raw in enumerate(rows, 1):
            count += 1
            try:
                parsed: GoldenExample | GoldenConversation
                if filename == "conversations.jsonl":
                    parsed = GoldenConversation.model_validate(raw)
                    categories = [parsed.category, *(t.category for t in parsed.turns)]
                else:
                    parsed = GoldenExample.model_validate(raw)
                    categories = [parsed.category]
            except ValidationError as exc:
                errors.append(f"{filename}:{index}: {exc.errors(include_url=False)}")
                continue
            if parsed.id in ids:
                errors.append(f"{filename}:{index}: duplicate id {parsed.id}")
            ids.add(parsed.id)
            invalid = [item for item in categories if item and item not in VALID_CATEGORIES]
            if invalid:
                errors.append(f"{filename}:{index}: invalid categories {invalid}")
            fingerprint = json.dumps(raw, sort_keys=True, separators=(",", ":"))
            if fingerprint in fingerprints:
                errors.append(f"{filename}:{index}: duplicate example")
            fingerprints.add(fingerprint)
            if isinstance(parsed, GoldenExample):
                if known_documents is not None:
                    missing = set(parsed.expected_document_titles) - known_documents
                    if missing:
                        errors.append(f"{parsed.id}: unknown documents {sorted(missing)}")
                if known_sections is not None:
                    missing = set(parsed.expected_sections) - known_sections
                    if missing:
                        errors.append(f"{parsed.id}: unknown sections {sorted(missing)}")
    return DatasetValidation(not errors, count, errors, digest.hexdigest())


def load_suite(root: Path, suite: str) -> list[GoldenExample | GoldenConversation]:
    root = _resolve_root(root)
    names = {
        "retrieval": ("retrieval.jsonl",),
        "answers": ("answers.jsonl", "refusal.jsonl", "conflicts.jsonl"),
        "conversations": ("conversations.jsonl",),
        "security": ("security.jsonl",),
        "full": GOLDEN_FILES,
    }.get(suite, (f"{suite}.jsonl",))
    result: list[GoldenExample | GoldenConversation] = []
    for name in names:
        for raw in load_jsonl(root / name):
            model = GoldenConversation if name == "conversations.jsonl" else GoldenExample
            result.append(model.model_validate(raw))
    return result
