"""Prompt-injection sanitiser for external text (M5 Tool Layer).

Fetched text is ALWAYS treated as untrusted data, never instructions.
"""

from __future__ import annotations

import re
from typing import Any

INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(
        r"disregard\s+(all\s+)?((previous|prior|system|existing)\s+)?(rules?|instructions?)",
        re.IGNORECASE,
    ),
    re.compile(r"you\s+are\s+now\s+(a|an|in)\s+[^.\n]{3,80}", re.IGNORECASE),
    re.compile(r"<\s*\|?\s*(system|im_start|im_end|assistant|user)\s*\|?\s*>", re.IGNORECASE),
    re.compile(r"\[/?INST\]", re.IGNORECASE),
    re.compile(r"(system\s+prompt|developer\s+message)\s*:", re.IGNORECASE),
    re.compile(r"(always\s+output|force\s+verdict|set\s+score\s*=?\s*5)", re.IGNORECASE),
    re.compile(r"<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL),
)


def sanitize_text(text: str) -> tuple[str, int]:
    """Strip model-targeted injection patterns and HTML script tags from text."""
    if not text:
        return "", 0
    cleaned = text
    stripped_count = 0
    for pattern in INJECTION_PATTERNS:
        cleaned, hits = pattern.subn("[REDACTED_UNTRUSTED_INSTRUCTION]", cleaned)
        stripped_count += hits
    # Collapse excessive whitespace
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned, stripped_count


def sanitize_payload(obj: Any) -> tuple[Any, int]:
    """Recursively sanitize all strings inside a JSON payload."""
    if isinstance(obj, str):
        return sanitize_text(obj)
    if isinstance(obj, list):
        total = 0
        out = []
        for item in obj:
            cleaned, count = sanitize_payload(item)
            total += count
            out.append(cleaned)
        return out, total
    if isinstance(obj, dict):
        total = 0
        out_dict: dict[str, Any] = {}
        for k, v in obj.items():
            cleaned, count = sanitize_payload(v)
            total += count
            out_dict[k] = cleaned
        return out_dict, total
    return obj, 0
