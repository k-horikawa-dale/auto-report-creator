"""Secret and PII redaction applied before anything is written to a report.

Chat logs routinely contain API keys pasted for debugging. Reports get shared,
so redaction runs by default and can only be disabled explicitly.
"""

from __future__ import annotations

import re
from typing import Dict, List, Pattern, Tuple

Rule = Tuple[str, Pattern[str], str]

# Order matters: the most specific patterns run first.
RULES: List[Rule] = [
    ("openai_key", re.compile(r"\bsk-(?:proj-|ant-|or-)?[A-Za-z0-9_-]{16,}\b"), "[REDACTED:openai_key]"),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{16,}\b"), "[REDACTED:anthropic_key]"),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"), "[REDACTED:github_token]"),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[REDACTED:github_token]"),
    ("slack_token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED:slack_token]"),
    ("google_key", re.compile(r"\bAIza[A-Za-z0-9_-]{30,}\b"), "[REDACTED:google_key]"),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED:aws_key]"),
    ("stripe_key", re.compile(r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}\b"), "[REDACTED:stripe_key]"),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED:private_key]"),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), "[REDACTED:jwt]"),
    ("bearer", re.compile(r"(?i)\b(bearer|token|api[_-]?key|secret|password|passwd)\b\s*[:=]\s*[\"']?([A-Za-z0-9._~+/-]{12,})[\"']?"), None),
    ("db_url", re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^\s\"'<>]+"), "[REDACTED:database_url]"),
    ("url_credentials", re.compile(r"\b(https?://)[^\s/:@]+:[^\s/@]+@"), None),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED:email]"),
    ("ipv4", re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\b"), "[REDACTED:ip]"),
    ("credit_card", re.compile(r"\b(?:\d[ -]?){13,16}\d\b"), "[REDACTED:card]"),
    ("phone", re.compile(r"(?<![\w.-])(?:\+\d{1,3}[- ]?)?(?:\(\d{2,4}\)[- ]?|\d{2,4}[- ])\d{2,4}[- ]\d{3,4}(?![\w.-])"), "[REDACTED:phone]"),
]

# Localhost and documentation addresses are not sensitive.
_IP_ALLOWLIST = {"127.0.0.1", "0.0.0.0", "255.255.255.255", "8.8.8.8", "1.1.1.1"}
_EMAIL_ALLOWLIST_DOMAINS = {"example.com", "example.org", "example.net"}


def _luhn(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if not 13 <= len(digits) <= 16:
        return False
    checksum = 0
    for i, digit in enumerate(reversed(digits)):
        if i % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def redact(text: str, enabled: bool = True) -> Tuple[str, Dict[str, int]]:
    """Return ``(clean_text, {rule_name: hit_count})``."""
    counts: Dict[str, int] = {}
    if not enabled or not text:
        return text, counts

    def bump(name: str) -> None:
        counts[name] = counts.get(name, 0) + 1

    for name, pattern, replacement in RULES:
        if name == "ipv4":
            def _ip_sub(match: "re.Match[str]") -> str:
                if match.group(0) in _IP_ALLOWLIST:
                    return match.group(0)
                bump(name)
                return "[REDACTED:ip]"

            text = pattern.sub(_ip_sub, text)
            continue

        if name == "email":
            def _email_sub(match: "re.Match[str]") -> str:
                domain = match.group(0).rsplit("@", 1)[-1].lower()
                if domain in _EMAIL_ALLOWLIST_DOMAINS:
                    return match.group(0)
                bump(name)
                return "[REDACTED:email]"

            text = pattern.sub(_email_sub, text)
            continue

        if name == "credit_card":
            def _card_sub(match: "re.Match[str]") -> str:
                if not _luhn(match.group(0)):
                    return match.group(0)
                bump(name)
                return "[REDACTED:card]"

            text = pattern.sub(_card_sub, text)
            continue

        if name == "bearer":
            def _bearer_sub(match: "re.Match[str]") -> str:
                bump(name)
                return "%s: [REDACTED:credential]" % match.group(1)

            text = pattern.sub(_bearer_sub, text)
            continue

        if name == "url_credentials":
            def _url_sub(match: "re.Match[str]") -> str:
                bump(name)
                return "%s[REDACTED:credentials]@" % match.group(1)

            text = pattern.sub(_url_sub, text)
            continue

        def _sub(match: "re.Match[str]", _replacement: str = replacement or "") -> str:
            bump(name)
            return _replacement

        text = pattern.sub(_sub, text)

    return text, counts


def merge_counts(target: Dict[str, int], extra: Dict[str, int]) -> Dict[str, int]:
    for key, value in extra.items():
        target[key] = target.get(key, 0) + value
    return target
