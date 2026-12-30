from __future__ import annotations

import json
from typing import Any, Dict

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class CredentialEncryptionError(RuntimeError):
    """Raised when encrypting or decrypting credential secrets fails."""


def _get_fernet() -> Fernet:
    settings = get_settings()
    key = settings.resolve_fernet_key()
    try:
        return Fernet(key)
    except Exception as exc:
        raise CredentialEncryptionError(
            "Invalid CREDENTIALS_ENCRYPTION_KEY. Generate one with Fernet.generate_key()."
        ) from exc


def encrypt_secret_payload(payload: Dict[str, Any]) -> str:
    fernet = _get_fernet()
    serialized = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return fernet.encrypt(serialized).decode("utf-8")


def decrypt_secret_payload(ciphertext: str) -> Dict[str, Any]:
    fernet = _get_fernet()
    try:
        decrypted = fernet.decrypt(ciphertext.encode("utf-8"))
        data = json.loads(decrypted.decode("utf-8"))
        if not isinstance(data, dict):
            raise CredentialEncryptionError("Decrypted credential payload is invalid.")
        return data
    except InvalidToken as exc:
        raise CredentialEncryptionError(
            "Unable to decrypt credential. Check CREDENTIALS_ENCRYPTION_KEY."
        ) from exc


def build_masked_preview(credential_type: str, payload: Dict[str, Any]) -> str:
    """Create a safe non-sensitive preview string for UI display."""
    def mask_val(val: str) -> str:
        if not val:
            return "••••"
        tail = val[-4:] if len(val) >= 4 else val[-1:]
        return f"••••{tail}"

    if credential_type == "api_key":
        key_name = str(payload.get("header_name", "X-API-Key"))
        return f"{key_name}: {mask_val(str(payload.get('api_key', '')))}"
    if credential_type == "bearer_token":
        return f"Bearer {mask_val(str(payload.get('token', '')))}"
    if credential_type == "basic_auth":
        user = str(payload.get("username", ""))
        return f"{user}:••••" if user else "basic:••••"
    if credential_type == "smtp":
        host = str(payload.get("host", ""))
        user = str(payload.get("username", ""))
        return f"{user}@{host}" if host else "smtp:configured"
    if credential_type == "webhook_secret":
        return f"HMAC {mask_val(str(payload.get('secret', '')))}"
    if credential_type == "custom_header":
        header = str(payload.get("header_name", "Header"))
        return f"{header}: {mask_val(str(payload.get('header_value', '')))}"
    return "••••configured"
