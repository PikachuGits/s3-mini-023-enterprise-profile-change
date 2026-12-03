from __future__ import annotations

import re
from collections.abc import Iterable

from app.errors import ContractError


_CONTACT_PATTERNS = (
    re.compile(r"(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)"),
    re.compile(r"(?i)(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Z]{2,}(?![\w.-])"),
    re.compile(r"(?i)(?:微信|微信号|wechat|weixin|qq号|telegram)\s*[:：=]?\s*[\w.-]{4,}"),
)
_UNSAFE_MARKUP = re.compile(r"(?is)<[^>]*>|javascript\s*:|data\s*:\s*text/html")
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


EDITABLE_TEXT_FIELDS = frozenset({"short_name", "intro", "industry_tags", "offer_tags", "need_tags"})


def validate_text(value: str, field: str) -> None:
    if _CONTROL_CHARACTERS.search(value) or _UNSAFE_MARKUP.search(value):
        raise ContractError(422, "CONTENT_REJECTED", f"Field '{field}' contains unsafe markup or control characters.")
    if any(pattern.search(value) for pattern in _CONTACT_PATTERNS):
        raise ContractError(422, "CONTACT_INFO_NOT_ALLOWED", f"Field '{field}' contains a contact pattern.")


def validate_text_values(field: str, value: str | Iterable[str]) -> None:
    if isinstance(value, str):
        validate_text(value, field)
        return
    for item in value:
        validate_text(item, field)
