"""Core data structures shared by parsers, analyzer and renderers."""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

_FENCE_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})[ \t]*([A-Za-z0-9_+#.-]*)[ \t]*$")

ROLE_USER = "user"
ROLE_ASSISTANT = "assistant"
ROLE_SYSTEM = "system"
ROLE_TOOL = "tool"
ROLE_OTHER = "other"

_ROLE_ALIASES = {
    "user": ROLE_USER,
    "human": ROLE_USER,
    "you": ROLE_USER,
    "you said": ROLE_USER,
    "me": ROLE_USER,
    "prompt": ROLE_USER,
    "customer": ROLE_USER,
    "\u8cea\u554f": ROLE_USER,
    "\u30e6\u30fc\u30b6\u30fc": ROLE_USER,
    "\u30e6\u30fc\u30b6": ROLE_USER,
    "assistant": ROLE_ASSISTANT,
    "ai": ROLE_ASSISTANT,
    "bot": ROLE_ASSISTANT,
    "gpt": ROLE_ASSISTANT,
    "chatgpt": ROLE_ASSISTANT,
    "chatgpt said": ROLE_ASSISTANT,
    "codex": ROLE_ASSISTANT,
    "claude": ROLE_ASSISTANT,
    "claude said": ROLE_ASSISTANT,
    "copilot": ROLE_ASSISTANT,
    "gemini": ROLE_ASSISTANT,
    "model": ROLE_ASSISTANT,
    "answer": ROLE_ASSISTANT,
    "\u56de\u7b54": ROLE_ASSISTANT,
    "\u30a2\u30b7\u30b9\u30bf\u30f3\u30c8": ROLE_ASSISTANT,
    "system": ROLE_SYSTEM,
    "developer": ROLE_SYSTEM,
    "instructions": ROLE_SYSTEM,
    "tool": ROLE_TOOL,
    "function": ROLE_TOOL,
    "tool_result": ROLE_TOOL,
    "terminal": ROLE_TOOL,
}


def normalize_role(name: Optional[str]) -> str:
    """Map a free-form speaker label onto a canonical role."""
    if not name:
        return ROLE_OTHER
    key = name.strip().strip("*_# ").lower()
    if key in _ROLE_ALIASES:
        return _ROLE_ALIASES[key]
    for alias, role in _ROLE_ALIASES.items():
        if key.startswith(alias):
            return role
    return ROLE_OTHER


@dataclass
class CodeBlock:
    """A fenced code block lifted out of a message."""

    language: str
    code: str
    message_index: int
    speaker: str = ""

    @property
    def line_count(self) -> int:
        return len(self.code.splitlines())


@dataclass
class Message:
    """One turn in a conversation."""

    role: str
    content: str
    author: str = ""
    timestamp: Optional[float] = None
    index: int = 0
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def display_name(self) -> str:
        return self.author or self.role

    @property
    def char_count(self) -> int:
        return len(self.content)

    @property
    def word_count(self) -> int:
        """Latin words plus CJK characters, which each carry roughly one word."""
        latin = len(re.findall(r"[A-Za-z0-9']+", self.content))
        cjk = len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", self.content))
        return latin + cjk

    @property
    def datetime(self) -> Optional[_dt.datetime]:
        if self.timestamp is None:
            return None
        try:
            return _dt.datetime.fromtimestamp(self.timestamp)
        except (OverflowError, OSError, ValueError):
            return None

    def text_without_code(self) -> str:
        """Message body with fenced code blocks removed."""
        out: List[str] = []
        fence: Optional[str] = None
        for line in self.content.splitlines():
            match = _FENCE_RE.match(line)
            if match:
                marker = match.group(2)
                if fence is None:
                    fence = marker[0] * 3
                    continue
                if marker[0] * 3 == fence:
                    fence = None
                    continue
            if fence is None:
                out.append(line)
        return "\n".join(out)

    def code_blocks(self) -> List["CodeBlock"]:
        blocks: List[CodeBlock] = []
        fence: Optional[str] = None
        language = ""
        buffer: List[str] = []

        def flush() -> None:
            code = "\n".join(buffer).strip("\n")
            if code.strip():
                blocks.append(
                    CodeBlock(
                        language=language or "text",
                        code=code,
                        message_index=self.index,
                        speaker=self.display_name,
                    )
                )

        for line in self.content.splitlines():
            match = _FENCE_RE.match(line)
            if match:
                marker = match.group(2)
                if fence is None:
                    fence = marker[0] * 3
                    language = (match.group(3) or "").lower()
                    buffer = []
                    continue
                if marker[0] * 3 == fence:
                    flush()
                    fence = None
                    language = ""
                    buffer = []
                    continue
            if fence is not None:
                buffer.append(line)
        if fence is not None and buffer:
            flush()
        return blocks


@dataclass
class Conversation:
    """A parsed chat log."""

    messages: List[Message] = field(default_factory=list)
    title: str = ""
    source: str = ""
    source_format: str = "unknown"
    meta: Dict[str, Any] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.messages)

    @property
    def is_empty(self) -> bool:
        return not any(m.content.strip() for m in self.messages)

    def timestamps(self) -> List[float]:
        return sorted(m.timestamp for m in self.messages if m.timestamp is not None)

    def renumber(self) -> "Conversation":
        for i, message in enumerate(self.messages):
            message.index = i
        return self
