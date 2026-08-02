import hashlib
import json
from typing import Any


def configuration_hash(configuration: dict[str, Any]) -> str:
    safe = {key: value for key, value in configuration.items() if "key" not in key.casefold()}
    payload = json.dumps(safe, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def evaluation_cache_key(
    *,
    example_id: str,
    document_version: str,
    prompt_version: str,
    model_version: str,
    configuration: dict[str, Any],
) -> str:
    return configuration_hash(
        {
            "example_id": example_id,
            "document_version": document_version,
            "prompt_version": prompt_version,
            "model_version": model_version,
            "configuration_hash": configuration_hash(configuration),
        }
    )
