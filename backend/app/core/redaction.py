from __future__ import annotations

import re
from typing import Any, Iterable, List, Optional

SENSITIVE_KEY_PATTERN = re.compile(
    r"(password|passwd|secret|token|api[-_]?key|authorization|auth|credential|private[-_]?key|cookie|session)",
    re.IGNORECASE,
)

BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
BASIC_PATTERN = re.compile(r"(Basic\s+)[A-Za-z0-9+/=]+", re.IGNORECASE)
REDACTED = "[REDACTED]"


def redact_text(text: str, known_secrets: Optional[Iterable[str]] = None) -> str:
    if not text:
        return text
    result = str(text)
    if known_secrets:
        for secret in known_secrets:
            if secret and len(secret) >= 4:
                result = result.replace(secret, REDACTED)
    result = BEARER_PATTERN.sub(r"\1" + REDACTED, result)
    result = BASIC_PATTERN.sub(r"\1" + REDACTED, result)
    return result


def redact_data(value: Any, known_secrets: Optional[List[str]] = None, depth: int = 0) -> Any:
    """Recursively redact sensitive keys and known secret values from JSON-like structures."""
    if depth > 12:
        return value
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if SENSITIVE_KEY_PATTERN.search(key_str) and not isinstance(v, (dict, list, bool, type(None))):
                sanitized[key_str] = REDACTED
            else:
                sanitized[key_str] = redact_data(v, known_secrets=known_secrets, depth=depth + 1)
        return sanitized
    if isinstance(value, list):
        return [redact_data(item, known_secrets=known_secrets, depth=depth + 1) for item in value]
    if isinstance(value, str):
        return redact_text(value, known_secrets=known_secrets)
    return value
