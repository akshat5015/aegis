"""Sensitive data redaction utilities for logs, events, and audit records."""

from __future__ import annotations

import re
from typing import Any

SENSITIVE_KEY_SUBSTRINGS = (
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "private_key",
    "ssn",
    "credit_card",
)

BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
EMAIL_SECRET_RE = re.compile(r"(password[\"']?\s*[:=]\s*[\"']?)[^\"',\s}]+", re.IGNORECASE)


def redact_string(value: str) -> str:
    value = BEARER_RE.sub(r"\1[REDACTED]", value)
    value = EMAIL_SECRET_RE.sub(r"\1[REDACTED]", value)
    return value


def redact_data(data: Any, depth: int = 0) -> Any:
    if depth > 8:
        return "[TRUNCATED]"
    if isinstance(data, dict):
        result: dict[str, Any] = {}
        for k, v in data.items():
            key_lower = str(k).lower()
            if any(sub in key_lower for sub in SENSITIVE_KEY_SUBSTRINGS):
                result[k] = "[REDACTED]"
            else:
                result[k] = redact_data(v, depth + 1)
        return result
    if isinstance(data, list):
        return [redact_data(item, depth + 1) for item in data[:100]]
    if isinstance(data, tuple):
        return [redact_data(item, depth + 1) for item in data[:100]]
    if isinstance(data, str):
        return redact_string(data)
    return data
