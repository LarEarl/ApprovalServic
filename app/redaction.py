import re
from collections.abc import Mapping, Sequence
from typing import Any


EMAIL_PATTERN = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
URL_PATTERN = re.compile(r"\bhttps?://\S+", re.IGNORECASE)
LONG_TOKEN_PATTERN = re.compile(r"\b[a-zA-Z0-9_-]{24,}\b")


REDACTED = "[REDACTED]"


def redact_sensitive_text(value: str | None) -> str | None:
    if value is None:
        return None
    redacted = EMAIL_PATTERN.sub(REDACTED, value)
    redacted = URL_PATTERN.sub(REDACTED, redacted)
    redacted = LONG_TOKEN_PATTERN.sub(REDACTED, redacted)
    return redacted


def sanitize_payload(payload: Any) -> Any:
    if isinstance(payload, str):
        return redact_sensitive_text(payload)
    if isinstance(payload, Mapping):
        return {str(k): sanitize_payload(v) for k, v in payload.items()}
    if isinstance(payload, Sequence) and not isinstance(payload, (str, bytes, bytearray)):
        return [sanitize_payload(v) for v in payload]
    return payload
