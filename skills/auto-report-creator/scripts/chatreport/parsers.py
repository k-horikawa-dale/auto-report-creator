"""Format detection and parsing for chat transcripts.

Supported inputs
----------------
* ChatGPT ``conversations.json`` export (mapping tree, one or many chats)
* Claude ``conversations.json`` export (``chat_messages``)
* Generic JSON: list of ``{role, content}`` or ``{"messages": [...]}``
* JSONL: one message object per line
* Markdown / plain-text transcripts with speaker labels

``parse`` sniffs the format; ``parse_file`` reads a path first.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .models import Conversation, Message, normalize_role

_NAME_CHARS = r"[A-Za-z0-9 _./\u00c0-\u024f\u3040-\u30ff\u4e00-\u9fff-]"

# Leading decorations stripped before speaker matching.
_HEADING_RE = re.compile(r"^(#{1,6})\s+")
_BULLET_RE = re.compile(r"^([-+>]|\*(?!\*))\s+")
_CLOCK_RE = re.compile(r"^[\[(](?P<clock>[0-9][0-9:/.\- TZ+]{2,24})[\])]\s*")
# ``**User:**`` / ``**User**:`` / ``__User__:``
_BOLD_RE = re.compile(
    r"^(?P<marker>\*\*|__)\s*(?P<name>%s{1,40}?)\s*(?::|\uff1a)?\s*(?P=marker)\s*(?::|\uff1a)?\s*(?P<rest>.*)$"
    % _NAME_CHARS
)
# ``User:`` / ``Assistant (2024-01-01):``
_PLAIN_RE = re.compile(
    r"^(?P<name>%s{1,40}?)\s*(?:\((?P<paren>[^)]{1,40})\))?\s*(?::|\uff1a)\s*(?P<rest>.*)$" % _NAME_CHARS
)

_CONTENT_KEYS = ("content", "text", "message", "body", "value", "parts")
_ROLE_KEYS = ("role", "author", "speaker", "from", "sender", "name", "user")
_TIME_KEYS = ("create_time", "timestamp", "created_at", "time", "ts", "date")

MAX_SPEAKER_WORDS = 5

_NON_SPEAKER_LABELS = {
    "note", "warning", "caution", "tip", "important", "http", "https", "example",
    "examples", "output", "input", "result", "results", "error", "errors", "usage",
    "todo", "fix", "see", "summary", "step", "steps", "reason", "cause", "problem",
    "solution", "context", "goal", "goals", "params", "parameters", "returns",
    "args", "arguments", "options", "default", "type", "types", "version", "status",
    "\u4f8b", "\u6ce8\u610f", "\u7d50\u679c", "\u624b\u9806", "\u76ee\u7684", "\u88dc\u8db3",
}


class ParseError(ValueError):
    """Raised when the input cannot be interpreted as a conversation."""


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _coerce_timestamp(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        seconds = float(value)
        if seconds > 1e11:  # milliseconds
            seconds /= 1000.0
        return seconds if 0 < seconds < 4e10 else None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.replace(".", "", 1).isdigit():
            return _coerce_timestamp(float(text))
        cleaned = text.replace("Z", "+00:00")
        for candidate in (cleaned, cleaned.split(".")[0]):
            try:
                import datetime as _dt

                return _dt.datetime.fromisoformat(candidate).timestamp()
            except ValueError:
                continue
    return None


def _flatten_content(value: Any) -> str:
    """Turn OpenAI/Anthropic style content payloads into plain text."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return "\n".join(part for part in (_flatten_content(v) for v in value) if part)
    if isinstance(value, dict):
        if "parts" in value:
            return _flatten_content(value["parts"])
        for key in ("text", "content", "input_text", "output_text", "value"):
            if key in value:
                return _flatten_content(value[key])
        if value.get("type") == "image_url":
            return "[image]"
        return ""
    return str(value)


def _first(mapping: Dict[str, Any], keys: Iterable[str]) -> Any:
    for key in keys:
        if key in mapping and mapping[key] not in (None, ""):
            return mapping[key]
    return None


def _message_from_dict(raw: Dict[str, Any], index: int) -> Optional[Message]:
    author = _first(raw, _ROLE_KEYS)
    if isinstance(author, dict):
        author = _first(author, ("role", "name")) or ""
    author = str(author or "")

    content_value = _first(raw, _CONTENT_KEYS)
    if content_value is None and "message" in raw and isinstance(raw["message"], dict):
        content_value = _first(raw["message"], _CONTENT_KEYS)
    content = _flatten_content(content_value).strip()
    if not content:
        return None

    meta = {}
    for key in ("model", "model_slug", "id", "channel"):
        if key in raw and isinstance(raw[key], (str, int, float)):
            meta[key] = raw[key]

    return Message(
        role=normalize_role(author),
        content=content,
        author=author,
        timestamp=_coerce_timestamp(_first(raw, _TIME_KEYS)),
        index=index,
        meta=meta,
    )


# --------------------------------------------------------------------------- #
# JSON parsers
# --------------------------------------------------------------------------- #
def _parse_chatgpt_mapping(node: Dict[str, Any]) -> Conversation:
    """Walk a ChatGPT export ``mapping`` tree in conversation order."""
    mapping = node.get("mapping") or {}
    ordered: List[Tuple[float, Dict[str, Any]]] = []
    for item in mapping.values():
        if not isinstance(item, dict):
            continue
        message = item.get("message")
        if not isinstance(message, dict):
            continue
        ordered.append((_coerce_timestamp(message.get("create_time")) or 0.0, message))

    # Prefer real tree order when the root is discoverable; fall back to time.
    root = None
    for key, item in mapping.items():
        if isinstance(item, dict) and not item.get("parent"):
            root = key
            break
    chain: List[Dict[str, Any]] = []
    if root:
        stack = [root]
        seen = set()
        while stack:
            key = stack.pop(0)
            if key in seen or key not in mapping:
                continue
            seen.add(key)
            item = mapping[key]
            if isinstance(item, dict):
                message = item.get("message")
                if isinstance(message, dict):
                    chain.append(message)
                stack = list(item.get("children") or []) + stack
    if not chain:
        chain = [m for _, m in sorted(ordered, key=lambda pair: pair[0])]

    messages: List[Message] = []
    for message in chain:
        author = message.get("author") or {}
        role = author.get("role") if isinstance(author, dict) else None
        content = _flatten_content(message.get("content")).strip()
        if not content:
            continue
        metadata = message.get("metadata") or {}
        meta = {}
        if isinstance(metadata, dict) and metadata.get("model_slug"):
            meta["model"] = metadata["model_slug"]
        messages.append(
            Message(
                role=normalize_role(role),
                content=content,
                author=str(role or ""),
                timestamp=_coerce_timestamp(message.get("create_time")),
                index=len(messages),
                meta=meta,
            )
        )
    return Conversation(
        messages=messages,
        title=str(node.get("title") or ""),
        source_format="chatgpt-export",
    )


def _parse_claude_export(node: Dict[str, Any]) -> Conversation:
    messages: List[Message] = []
    for raw in node.get("chat_messages") or []:
        if not isinstance(raw, dict):
            continue
        content = _flatten_content(raw.get("content") or raw.get("text")).strip()
        if not content:
            continue
        sender = raw.get("sender") or raw.get("role") or ""
        messages.append(
            Message(
                role=normalize_role(sender),
                content=content,
                author=str(sender),
                timestamp=_coerce_timestamp(raw.get("created_at")),
                index=len(messages),
            )
        )
    return Conversation(
        messages=messages,
        title=str(node.get("name") or node.get("title") or ""),
        source_format="claude-export",
    )


def _looks_like_messages(items: List[Any]) -> bool:
    hits = 0
    for item in items[:20]:
        if isinstance(item, dict) and (
            _first(item, _ROLE_KEYS) is not None or _first(item, _CONTENT_KEYS) is not None
        ):
            hits += 1
    return hits >= max(1, min(len(items), 3) - 1)


def parse_json_payload(payload: Any) -> Conversation:
    """Build a conversation from already-decoded JSON."""
    if isinstance(payload, dict):
        if "mapping" in payload:
            return _parse_chatgpt_mapping(payload)
        if "chat_messages" in payload:
            return _parse_claude_export(payload)
        for key in ("messages", "conversation", "items", "turns", "history", "log"):
            if isinstance(payload.get(key), list):
                conversation = parse_json_payload(payload[key])
                conversation.title = str(
                    payload.get("title") or payload.get("name") or conversation.title or ""
                )
                return conversation
        raise ParseError("JSON object has no recognizable message list")

    if isinstance(payload, list):
        if not payload:
            raise ParseError("JSON array is empty")
        # A list of full conversation exports: merge them in order.
        if all(isinstance(item, dict) for item in payload) and any(
            "mapping" in item or "chat_messages" in item for item in payload
        ):
            merged = Conversation(source_format="chatgpt-export")
            titles: List[str] = []
            for item in payload:
                part = parse_json_payload(item)
                if part.title:
                    titles.append(part.title)
                merged.messages.extend(part.messages)
            merged.title = titles[0] if len(titles) == 1 else ""
            merged.meta["conversation_count"] = len(payload)
            return merged.renumber()
        if _looks_like_messages(payload):
            messages: List[Message] = []
            for raw in payload:
                if not isinstance(raw, dict):
                    if isinstance(raw, str) and raw.strip():
                        messages.append(
                            Message(role="other", content=raw.strip(), index=len(messages))
                        )
                    continue
                message = _message_from_dict(raw, len(messages))
                if message is not None:
                    messages.append(message)
            if not messages:
                raise ParseError("no messages with content found in JSON array")
            return Conversation(messages=messages, source_format="json")
    raise ParseError("unsupported JSON structure")


def parse_jsonl(text: str) -> Conversation:
    messages: List[Message] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, dict):
            if "mapping" in raw or "chat_messages" in raw:
                messages.extend(parse_json_payload(raw).messages)
                continue
            message = _message_from_dict(raw, len(messages))
            if message is not None:
                messages.append(message)
    if not messages:
        raise ParseError("no messages found in JSONL input")
    return Conversation(messages=messages, source_format="jsonl").renumber()


# --------------------------------------------------------------------------- #
# text parser
# --------------------------------------------------------------------------- #
def _speaker_at(line: str) -> Optional[Tuple[str, str, Optional[str]]]:
    """Return ``(name, rest, clock)`` when the line opens a new turn."""
    if not line.strip() or line.startswith(("```", "~~~", "    ", "\t")):
        return None

    rest_of_line = line.strip()
    decorated = False
    is_heading = False

    heading = _HEADING_RE.match(rest_of_line)
    if heading:
        rest_of_line = rest_of_line[heading.end() :]
        decorated = True
        is_heading = True
    else:
        bullet = _BULLET_RE.match(rest_of_line)
        if bullet:
            rest_of_line = rest_of_line[bullet.end() :]

    clock: Optional[str] = None
    clock_match = _CLOCK_RE.match(rest_of_line)
    if clock_match:
        clock = clock_match.group("clock")
        rest_of_line = rest_of_line[clock_match.end() :]
        decorated = True

    bold = _BOLD_RE.match(rest_of_line)
    if bold:
        name = (bold.group("name") or "").strip()
        rest = bold.group("rest") or ""
        decorated = True
    else:
        plain = _PLAIN_RE.match(rest_of_line)
        if plain:
            name = (plain.group("name") or "").strip()
            rest = plain.group("rest") or ""
            if plain.group("paren"):
                clock = clock or plain.group("paren")
        elif is_heading and normalize_role(rest_of_line.strip("*_ ")) != "other":
            # A heading that is only a role name: "## Assistant"
            name = rest_of_line.strip("*_ ")
            rest = ""
        else:
            return None

    name = name.strip("*_ \t")
    if not name or len(name.split()) > MAX_SPEAKER_WORDS:
        return None
    if name.lower() in _NON_SPEAKER_LABELS:
        return None

    if normalize_role(name) == "other":
        if not decorated:
            # Unknown label with no formatting cue: only accept a short proper name,
            # so prose like "One caveat: ..." is not mistaken for a speaker.
            if not re.fullmatch(r"[A-Z][\w.'-]{0,20}(?: [A-Z][\w.'-]{0,20})?", name):
                return None
        if len(name) > 32:
            return None
    return name, rest, clock


def parse_text(text: str) -> Conversation:
    """Parse a markdown or plain-text transcript."""
    lines = text.splitlines()
    title = ""
    start = 0
    for i, line in enumerate(lines[:5]):
        if line.startswith("# ") and _speaker_at(line) is None:
            title = line[2:].strip()
            start = i + 1
            break

    messages: List[Message] = []
    current_name: Optional[str] = None
    current_clock: Optional[str] = None
    buffer: List[str] = []
    in_fence = False
    fence_marker = ""

    def flush() -> None:
        content = "\n".join(buffer).strip()
        if not content:
            return
        name = current_name or "other"
        messages.append(
            Message(
                role=normalize_role(name),
                content=content,
                author=name if current_name else "",
                timestamp=_coerce_timestamp(current_clock),
                index=len(messages),
                meta={"clock": current_clock} if current_clock else {},
            )
        )

    for line in lines[start:]:
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            marker = stripped[:3]
            if not in_fence:
                in_fence, fence_marker = True, marker
            elif marker == fence_marker:
                in_fence, fence_marker = False, ""
            buffer.append(line)
            continue
        if not in_fence:
            if stripped in {"---", "***", "___"} and buffer:
                continue
            found = _speaker_at(line)
            if found is not None:
                name, rest, clock = found
                flush()
                current_name, current_clock = name, clock
                buffer = [rest] if rest.strip() else []
                continue
        buffer.append(line)
    flush()

    if not messages:
        raise ParseError("no speaker turns detected in text input")
    return Conversation(messages=messages, title=title, source_format="text")


# --------------------------------------------------------------------------- #
# entry points
# --------------------------------------------------------------------------- #
def parse(text: str, source: str = "") -> Conversation:
    """Sniff the format of ``text`` and parse it into a Conversation."""
    if not text or not text.strip():
        raise ParseError("input is empty")

    stripped = text.lstrip()
    conversation: Optional[Conversation] = None

    if stripped[:1] in "[{":
        decoded_ok = False
        try:
            payload = json.loads(text)
            decoded_ok = True
        except json.JSONDecodeError:
            payload = None

        if decoded_ok:
            # Valid JSON with an unusable shape is a real error. Falling back to the
            # text parser here would silently produce a nonsense single-message report.
            conversation = parse_json_payload(payload)
        else:
            try:
                conversation = parse_jsonl(text)
            except ParseError:
                conversation = None

    if conversation is None:
        conversation = parse_text(text)

    conversation.messages = [m for m in conversation.messages if m.content.strip()]
    if not conversation.messages:
        raise ParseError("conversation contains no non-empty messages")
    conversation.source = source
    return conversation.renumber()


def parse_file(path: str) -> Conversation:
    """Read ``path`` and parse it. ``-`` is not handled here (see cli)."""
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    conversation = parse(text, source=os.path.basename(path))
    if not conversation.title:
        stem = os.path.splitext(os.path.basename(path))[0]
        conversation.title = stem.replace("-", " ").replace("_", " ").strip()
    return conversation
