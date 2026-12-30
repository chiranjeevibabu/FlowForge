from __future__ import annotations

import re
from typing import Any, Dict

TOKEN_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def lookup_path(context: Dict[str, Any], path: str) -> Any:
    """Safely resolve a dot-separated path (supports numeric list indices).

    Never evaluates code or accesses private/dunder attributes.
    """
    cleaned = path.strip()
    if cleaned.startswith("$"):
        cleaned = cleaned[1:]
    parts = [p for p in cleaned.split(".") if p]
    current: Any = context
    for part in parts:
        if part.startswith("_"):
            return None
        if isinstance(current, dict):
            if part in current:
                current = current[part]
            else:
                return None
        elif isinstance(current, list):
            if part.isdigit():
                idx = int(part)
                if 0 <= idx < len(current):
                    current = current[idx]
                else:
                    return None
            else:
                return None
        else:
            return None
    return current


def resolve_value(value: Any, context: Dict[str, Any]) -> Any:
    """Recursively interpolate {{expression}} placeholders inside strings, lists, and dicts."""
    if isinstance(value, str):
        stripped = value.strip()
        # Preserve original type when the entire string is a single expression
        full_match = TOKEN_RE.fullmatch(stripped)
        if full_match:
            resolved = lookup_path(context, full_match.group(1))
            return resolved

        def _replacer(match: re.Match[str]) -> str:
            resolved = lookup_path(context, match.group(1))
            if resolved is None:
                return ""
            return str(resolved)

        return TOKEN_RE.sub(_replacer, value)
    if isinstance(value, list):
        return [resolve_value(item, context) for item in value]
    if isinstance(value, dict):
        return {k: resolve_value(v, context) for k, v in value.items()}
    return value
