"""Turn a Conversation into an Analysis: the structured facts a report needs."""

from __future__ import annotations

import datetime as _dt
import re
from collections import Counter, OrderedDict
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .models import Conversation, Message
from . import textutil as tu

# --------------------------------------------------------------------------- #
# cue phrases
# --------------------------------------------------------------------------- #
# Japanese cues are grouped by the grammatical pattern real decisions take, not by
# textbook forms. These were derived from actual working-session transcripts where
# the earlier "\u3057\u307e\u3057\u3087\u3046"-style patterns missed the most consequential sentences.
DECISION_CUES = [
    (r"\bwe(?:'ll| will| should| are going to| decided to| agreed to)\b", 3.0),
    (r"\blet'?s\s+(?:go with|use|stick with|do|ship|adopt)\b", 3.0),
    (r"\b(?:decision|decided|conclusion|agreed|consensus|final answer)\b", 3.0),
    (r"\bgoing with\b|\bwe chose\b|\bwe picked\b|\bthe plan is\b", 2.5),
    (r"\b(?:instead of|rather than)\b.*\bwe\b", 1.5),
    (r"\bI(?:'ll| will)\s+(?:use|go with|switch|implement)\b", 2.0),
    (r"(?:\u3053\u3046|\u3053\u306e\u65b9\u91dd\u3067|\u3053\u3061\u3089\u3067)\u3044\u304d\u307e\u3059|\u306b\u6c7a\u3081\u307e\u3057\u305f|\u65b9\u91dd\u3068\u3057\u3066|\u7d50\u8ad6", 3.0),
    (r"\u63a1\u7528\u3057\u307e\u3059|\u63a1\u7528\u3059\u308b|\u3067\u9032\u3081\u307e\u3059|\u3067\u3044\u304d\u307e\u3059|\u3068\u3057\u307e\u3057\u3087\u3046", 2.5),
    # "\u3053\u3068\u306b\u3057\u307e\u3057\u305f" / "\u3088\u3046\u306b\u3057\u307e\u3059" - the most common way a settled choice is stated
    (r"\u3053\u3068\u306b\u3057\u307e\u3057\u305f|\u3053\u3068\u306b\u3057\u307e\u3059|\u3088\u3046\u306b\u3057\u307e\u3057\u305f|\u3088\u3046\u306b\u3057\u307e\u3059", 3.0),
    # switching / revising an earlier plan
    (r"\u306b\u5207\u308a\u66ff\u3048\u307e\u3059|\u306b\u5207\u308a\u66ff\u3048\u307e\u3057\u305f|\u306b\u6539\u3081\u307e\u3057\u305f|\u306b\u5909\u66f4\u3057\u307e\u3057\u305f|\u306b\u898b\u76f4\u3057\u307e\u3057\u305f", 3.0),
    # selecting an option
    (r"\u3092\u9078\u3073\u307e\u3057\u305f|\u3092\u9078\u629e\u3057\u307e\u3057\u305f|\u306b\u3057\u307e\u3059\u3002|\u3092\u4f7f\u3046\u65b9\u5411\u3067|\u3092\u63a1\u308a\u307e\u3059", 2.5),
    # ruling an option out is a decision too
    (r"\u306f\u4f7f\u308f\u306a\u3044|\u306f\u898b\u9001\u308a|\u306f\u53d6\u308a\u3084\u3081|\u306f\u4e0d\u8981\u3067\u3059", 2.5),
    (r"\u6700\u7d42\u7684\u306b|\u6700\u7d42\u7684\u306a\u5224\u65ad|\u5408\u610f\u3057\u307e\u3057\u305f|\u78ba\u5b9a\u3067\u3059", 2.5),
    # Conversational English. People write "settled on", not "we have decided to".
    (r"\bsettled on\b|\blanded on\b|\bwent with\b|\bended up (?:with|going|using|choosing)\b", 2.5),
    (r"\b(?:switching|moving|migrating) to\b", 2.5),
    (r"\b(?:we|I)(?:'re| are| am)?\s*not (?:going to|gonna)\s+(?:use|do|ship|add|build)\b", 2.5),
    (r"\bruled out\b|\bin favou?r of\b", 2.5),
    (r"\bthat(?:'s| is) the (?:approach|plan|direction)\b", 2.5),
]

ACTION_CUES = [
    (r"^\s*(?:todo|TODO|next step|next steps|action item)\b", 3.5),
    (r"\b(?:you should|you can|you need to|make sure to|remember to|be sure to)\b", 2.0),
    (r"\b(?:I'?ll|we'?ll)\s+(?:add|create|write|update|fix|implement|refactor|deploy|test)\b", 2.5),
    (r"\bnext,?\s+(?:we|you|I)\b", 2.0),
    (r"^\s*(?:\d+[.)]|[-*])\s+(?:add|create|write|update|fix|run|install|configure|deploy|test|check|verify|review)\b", 2.5),
    (r"\u3057\u3066\u304f\u3060\u3055\u3044|\u3059\u308b\u5fc5\u8981|\u5fc5\u8981\u304c\u3042\u308a\u307e\u3059|\u6b21\u306e\u30b9\u30c6\u30c3\u30d7|\u3059\u3079\u304d\u3067\u3059", 2.5),
    (r"\u5bfe\u5fdc\u3057\u307e\u3059|\u8ffd\u52a0\u3057\u307e\u3059|\u4fee\u6b63\u3057\u307e\u3059|\u5b9f\u88c5\u3057\u307e\u3059|\u691c\u8a3c\u3057\u307e\u3059", 2.5),
    # causative "\u5bfe\u5fdc\u3055\u305b\u307e\u3059" and "\u3057\u3066\u304a\u304d\u307e\u3059" forms
    (r"\u3055\u305b\u307e\u3059\u3002|\u3055\u305b\u307e\u3057\u305f\u3002|\u3057\u3066\u304a\u304d\u307e\u3059|\u3057\u3066\u304a\u304d\u307e\u3057\u305f", 2.5),
    # generic "<verb>\u3057\u307e\u3059" commitments seen in working sessions
    (r"\u8ffd\u8a18\u3057\u307e\u3059|\u5c0e\u5165\u3057\u307e\u3059|\u4f5c\u6210\u3057\u307e\u3059|\u524a\u9664\u3057\u307e\u3059|\u79fb\u884c\u3057\u307e\u3059|\u66f4\u65b0\u3057\u307e\u3059|\u8abf\u6574\u3057\u307e\u3059|\u62e1\u5145\u3057\u307e\u3059", 2.5),
    (r"\u304a\u9858\u3044\u3057\u307e\u3059|\u3054\u78ba\u8a8d\u304f\u3060\u3055\u3044|\u5fd8\u308c\u305a\u306b", 2.0),
    (r"\blet(?:'s| us)\s+(?:add|create|write|update|fix|run|check|document|test|track)\b", 2.5),
    (r"\bworth (?:adding|doing|checking|testing|documenting|tracking)\b", 2.5),
    (r"\bneeds? (?:a )?follow[- ]?up\b|\bfollow[- ]?up:", 2.5),
]

OPEN_QUESTION_CUES = [
    (r"\b(?:not sure|unclear|unknown|open question|still need to|need to decide|TBD|to be determined)\b", 3.0),
    (r"\b(?:we (?:should|could) (?:investigate|explore|revisit|look into))\b", 2.0),
    (r"\b(?:blocked|blocker|waiting on|depends on)\b", 2.0),
    (r"\u672a\u5b9a|\u8981\u691c\u8a0e|\u5206\u304b\u3089\u306a\u3044|\u4e0d\u660e|\u4fdd\u7559|\u5f8c\u3067\u691c\u8a0e|\u8ab2\u984c", 2.5),
]

PROBLEM_CUES = [
    (r"\b(?:error|fails?|failing|failed|broken|bug|crash|exception|doesn'?t work|not working|issue|problem)\b", 2.0),
    (r"\u30a8\u30e9\u30fc|\u5931\u6557|\u52d5\u304b\u306a\u3044|\u4e0d\u5177\u5408|\u554f\u984c|\u843d\u3061\u308b", 2.0),
    # bugs described as something being missed or broken, without the word "\u30a8\u30e9\u30fc"
    (r"\u53d6\u308a\u3053\u307c\u3057|\u629c\u3051\u843d\u3061|\u6f0f\u308c\u3066|\u8aa4\u691c\u77e5|\u610f\u56f3\u3057\u306a\u3044|\u60f3\u5b9a\u5916", 2.5),
    (r"\u901a\u3089\u306a\u3044|\u901a\u3089\u306a\u304f\u306a|\u58ca\u308c\u3066|\u6b62\u307e\u3063\u3066|\u9045\u3044\u3067\u3059|\u30bf\u30a4\u30e0\u30a2\u30a6\u30c8", 2.5),
    # Symptoms described without the word "error"
    (r"\b(?:dropping|drops|skipped|skipping|missed|missing|swallow(?:s|ed)?)\b.*\b(?:label|case|event|record|message|input|value)s?\b", 2.5),
    (r"\bno longer (?:passes|works|builds|runs)\b|\bstopped working\b|\bregressed\b", 2.5),
    (r"\btiming out\b|\btimes out\b|\bhangs?\b|\bstalls?\b|\bflaky\b", 2.5),
]

SOLUTION_CUES = [
    (r"\b(?:fixed|resolved|works now|solved|the fix is|root cause|because|turns out|the issue was)\b", 2.0),
    (r"\u89e3\u6c7a|\u4fee\u6b63\u3057\u307e\u3057\u305f|\u539f\u56e0\u306f|\u76f4\u308a\u307e\u3057\u305f|\u52d5\u304d\u307e\u3057\u305f", 2.0),
    (r"\u539f\u56e0\u3067\u3057\u305f|\u539f\u56e0\u3092\u7279\u5b9a|\u5bfe\u51e6\u3057\u307e\u3057\u305f|\u5fa9\u65e7\u3057\u307e\u3057\u305f|\u901a\u308b\u3088\u3046\u306b\u306a\u308a\u307e\u3057\u305f", 2.5),
    (r"\u3067\u89e3\u6d88|\u56de\u907f\u3057\u307e\u3057\u305f|\u30ef\u30fc\u30af\u30a2\u30e9\u30a6\u30f3\u30c9", 2.0),
    (r"\bturned out to be\b|\bculprit\b|\bdid the trick\b|\bthat sorted it\b", 2.5),
    (r"\bworks? (?:after|once|when)\b|\bpasses now\b|\bgreen now\b", 2.5),
]

_COMPILED = {
    "decision": [(re.compile(p, re.IGNORECASE), w) for p, w in DECISION_CUES],
    "action": [(re.compile(p, re.IGNORECASE), w) for p, w in ACTION_CUES],
    "open_question": [(re.compile(p, re.IGNORECASE), w) for p, w in OPEN_QUESTION_CUES],
    "problem": [(re.compile(p, re.IGNORECASE), w) for p, w in PROBLEM_CUES],
    "solution": [(re.compile(p, re.IGNORECASE), w) for p, w in SOLUTION_CUES],
}

_QUESTION_RE = re.compile(r"[?\uff1f]\s*$")


# --------------------------------------------------------------------------- #
# result types
# --------------------------------------------------------------------------- #
@dataclass
class Insight:
    """A sentence pulled from the chat, tagged with why it matters."""

    kind: str
    text: str
    speaker: str
    message_index: int
    score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Topic:
    label: str
    terms: List[str]
    weight: float
    message_indexes: List[int] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Analysis:
    title: str
    summary: str
    stats: Dict[str, Any]
    topics: List[Topic]
    decisions: List[Insight]
    actions: List[Insight]
    open_questions: List[Insight]
    problems: List[Insight]
    solutions: List[Insight]
    questions: List[Insight]
    keywords: List[Tuple[str, float, int]]
    entities: Dict[str, List[Tuple[str, int]]]
    timeline: List[Dict[str, Any]]
    code_blocks: List[Dict[str, Any]]
    redactions: Dict[str, int] = field(default_factory=dict)
    language: str = "en"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "summary": self.summary,
            "language": self.language,
            "stats": self.stats,
            "topics": [t.to_dict() for t in self.topics],
            "decisions": [i.to_dict() for i in self.decisions],
            "actions": [i.to_dict() for i in self.actions],
            "open_questions": [i.to_dict() for i in self.open_questions],
            "problems": [i.to_dict() for i in self.problems],
            "solutions": [i.to_dict() for i in self.solutions],
            "questions": [i.to_dict() for i in self.questions],
            "keywords": [
                {"term": t, "score": round(s, 4), "messages": d} for t, s, d in self.keywords
            ],
            "entities": {
                key: [{"value": v, "count": c} for v, c in items]
                for key, items in self.entities.items()
            },
            "timeline": self.timeline,
            "code_blocks": self.code_blocks,
            "redactions": self.redactions,
        }


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def detect_language(text: str) -> str:
    ja = len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", text))
    en = len(re.findall(r"[A-Za-z]", text))
    return "ja" if ja * 3 > en else "en"


def _clean_sentence(sentence: str) -> str:
    sentence = " ".join(sentence.split())
    sentence = re.sub(r"^\*\*(.+?)\*\*:?\s*", r"\1: ", sentence)
    sentence = sentence.strip("`*_ ")
    return sentence


def _cue_score(sentence: str, kind: str) -> float:
    score = 0.0
    for pattern, weight in _COMPILED[kind]:
        if pattern.search(sentence):
            score += weight
    return score


def _dedupe(insights: List[Insight], limit: int) -> List[Insight]:
    """Drop near-duplicates by token overlap, keeping the highest scored."""
    kept: List[Insight] = []
    seen_tokens: List[set] = []
    for insight in sorted(insights, key=lambda i: -i.score):
        tokens = set(tu.tokenize(insight.text))
        if not tokens:
            continue
        duplicate = False
        for existing in seen_tokens:
            overlap = len(tokens & existing) / max(1, min(len(tokens), len(existing)))
            if overlap > 0.65:
                duplicate = True
                break
        if duplicate:
            continue
        kept.append(insight)
        seen_tokens.append(tokens)
        if len(kept) >= limit:
            break
    return sorted(kept, key=lambda i: i.message_index)


def _collect(
    messages: List[Message],
    kind: str,
    keyword_terms: List[str],
    limit: int,
    roles: Optional[set] = None,
    min_score: float = 1.0,
) -> List[Insight]:
    weights = {term: 1.0 / (1 + rank * 0.15) for rank, term in enumerate(keyword_terms)}
    found: List[Insight] = []
    for message in messages:
        if roles and message.role not in roles:
            continue
        for sentence in tu.split_sentences(message.text_without_code()):
            if not 20 <= len(sentence) <= 320:
                continue
            score = _cue_score(sentence, kind)
            if score < min_score:
                continue
            tokens = tu.tokenize(sentence)
            relevance = sum(weights.get(t, 0.0) for t in tokens) / max(1, len(tokens) ** 0.5)
            found.append(
                Insight(
                    kind=kind,
                    text=_clean_sentence(sentence),
                    speaker=message.display_name,
                    message_index=message.index,
                    score=round(score + relevance, 3),
                )
            )
    return _dedupe(found, limit)


def _collect_questions(messages: List[Message], limit: int) -> List[Insight]:
    found: List[Insight] = []
    for message in messages:
        if message.role not in {"user", "other"}:
            continue
        for sentence in tu.split_sentences(message.text_without_code()):
            if not _QUESTION_RE.search(sentence) or not 12 <= len(sentence) <= 240:
                continue
            found.append(
                Insight(
                    kind="question",
                    text=_clean_sentence(sentence),
                    speaker=message.display_name,
                    message_index=message.index,
                    score=round(2.0 + min(len(sentence), 160) / 160.0, 3),
                )
            )
    return _dedupe(found, limit)


def _build_topics(messages: List[Message], keywords: List[Tuple[str, float, int]], limit: int) -> List[Topic]:
    """Group top keywords into topics using Jaccard similarity of the messages
    each term appears in. Terms discussed together end up in the same topic."""
    if not keywords:
        return []
    terms = [term for term, _, _ in keywords[:20]]
    scores = {term: score for term, score, _ in keywords}
    index_by_position = {i: message.index for i, message in enumerate(messages)}
    per_message = [set(tu.tokenize(m.text_without_code())) & set(terms) for m in messages]

    # Inverted index: term -> positions of messages mentioning it.
    postings: Dict[str, set] = {term: set() for term in terms}
    for position, token_set in enumerate(per_message):
        for term in token_set:
            postings[term].add(position)

    def similarity(a: str, b: str) -> float:
        pa, pb = postings[a], postings[b]
        if not pa or not pb:
            return 0.0
        return len(pa & pb) / len(pa | pb)

    used: set = set()
    topics: List[Topic] = []
    used_summaries: List[set] = []
    for term in sorted(terms, key=lambda t: -scores.get(t, 0.0)):
        if term in used or not postings[term]:
            continue
        partners = sorted(
            (
                (similarity(term, other), other)
                for other in terms
                if other != term and other not in used and similarity(term, other) >= 0.34
            ),
            key=lambda pair: (-pair[0], -scores.get(pair[1], 0.0)),
        )
        group = [term] + [other for _, other in partners[:3]]
        used.update(group)
        positions = set()
        for member in group:
            positions |= postings[member]
        if not positions:
            continue
        # A lone term mentioned once is noise, not a topic.
        if len(group) == 1 and len(positions) < 2:
            continue
        indexes = sorted(index_by_position[p] for p in positions)
        weight = sum(scores.get(t, 0.0) for t in group)
        label = " / ".join(tu.title_case_term(t) for t in group[:3])
        text = "\n".join(messages[p].text_without_code() for p in sorted(positions)[:12])
        # Bias the summary toward this topic's own terms so neighbouring topics do
        # not all quote the same high-scoring sentence.
        summary = tu.summarize(text, group * 3 + terms, max_sentences=2, max_chars=260)
        summary_tokens = set(tu.tokenize(summary))
        if summary_tokens and any(
            len(summary_tokens & seen) / max(1, min(len(summary_tokens), len(seen))) > 0.8
            for seen in used_summaries
        ):
            continue
        used_summaries.append(summary_tokens)
        topics.append(
            Topic(
                label=label,
                terms=group,
                weight=round(weight, 3),
                message_indexes=indexes[:40],
                summary=summary,
            )
        )
        if len(topics) >= limit:
            break
    return topics


def _entities(messages: List[Message]) -> Dict[str, List[Tuple[str, int]]]:
    buckets: Dict[str, Counter] = {
        "urls": Counter(),
        "repos": Counter(),
        "files": Counter(),
        "commands": Counter(),
        "errors": Counter(),
    }
    for message in messages:
        content = message.content
        buckets["urls"].update(tu.extract_urls(content))
        buckets["repos"].update(tu.extract_repos(content))
        buckets["files"].update(tu.extract_paths(content))
        buckets["commands"].update(tu.extract_commands(content))
        buckets["errors"].update(tu.extract_errors(content))
    return {key: counter.most_common(15) for key, counter in buckets.items()}


def _stats(conversation: Conversation) -> Dict[str, Any]:
    messages = conversation.messages
    role_counts: Counter = Counter(m.role for m in messages)
    words_by_role: Counter = Counter()
    for message in messages:
        words_by_role[message.role] += message.word_count

    timestamps = conversation.timestamps()
    duration_minutes: Optional[float] = None
    started: Optional[str] = None
    ended: Optional[str] = None
    if len(timestamps) >= 2:
        duration_minutes = round((timestamps[-1] - timestamps[0]) / 60.0, 1)
    if timestamps:
        try:
            started = _dt.datetime.fromtimestamp(timestamps[0]).isoformat(timespec="minutes")
            ended = _dt.datetime.fromtimestamp(timestamps[-1]).isoformat(timespec="minutes")
        except (OverflowError, OSError, ValueError):
            started = ended = None

    code_blocks = [b for m in messages for b in m.code_blocks()]
    languages: Counter = Counter(b.language for b in code_blocks if b.language != "text")
    total_words = sum(words_by_role.values())

    return {
        "message_count": len(messages),
        "messages_by_role": dict(role_counts),
        "word_count": total_words,
        "words_by_role": dict(words_by_role),
        "avg_words_per_message": round(total_words / max(1, len(messages)), 1),
        "longest_message_words": max((m.word_count for m in messages), default=0),
        "code_block_count": len(code_blocks),
        "code_line_count": sum(b.line_count for b in code_blocks),
        "code_languages": dict(languages.most_common(10)),
        "turn_pairs": min(role_counts.get("user", 0), role_counts.get("assistant", 0)),
        "duration_minutes": duration_minutes,
        "started_at": started,
        "ended_at": ended,
        "source_format": conversation.source_format,
        "source": conversation.source,
    }


def _timeline(messages: List[Message], keyword_terms: List[str], max_points: int = 12) -> List[Dict[str, Any]]:
    """Segment the chat into phases and summarize each."""
    if not messages:
        return []
    segments = min(max_points, max(3, len(messages) // 4 or 1))
    size = max(1, len(messages) // segments)
    points: List[Dict[str, Any]] = []
    for start in range(0, len(messages), size):
        chunk = messages[start : start + size]
        text = "\n".join(m.text_without_code() for m in chunk)
        if not text.strip():
            continue
        local = [t for t, _, _ in tu.keyword_scores([m.text_without_code() for m in chunk], top_n=4)]
        points.append(
            {
                "range": [chunk[0].index, chunk[-1].index],
                "label": " / ".join(tu.title_case_term(t) for t in local[:3]) or "Discussion",
                "summary": tu.summarize(text, local + keyword_terms, max_sentences=2, max_chars=240),
                "message_count": len(chunk),
                "timestamp": chunk[0].timestamp,
            }
        )
        if len(points) >= max_points:
            break
    return points


def _derive_title(conversation: Conversation, keywords: List[Tuple[str, float, int]], language: str) -> str:
    if conversation.title and len(conversation.title) > 3:
        return conversation.title.strip()
    first_user = next((m for m in conversation.messages if m.role == "user"), None)
    if first_user:
        sentences = tu.split_sentences(first_user.text_without_code())
        if sentences:
            candidate = _clean_sentence(sentences[0])
            if 10 <= len(candidate) <= 90:
                return candidate.rstrip(".?!\u3002\uff1f")
    top = [tu.title_case_term(t) for t, _, _ in keywords[:3]]
    if top:
        joined = ", ".join(top)
        return ("%s\u306b\u95a2\u3059\u308b\u4f1a\u8a71" % joined) if language == "ja" else ("Conversation on %s" % joined)
    return "Chat Report"


def analyze(
    conversation: Conversation,
    max_topics: int = 6,
    max_items: int = 8,
    redactions: Optional[Dict[str, int]] = None,
) -> Analysis:
    """Produce the structured Analysis used by every renderer."""
    messages = conversation.messages
    substantive = [m for m in messages if m.role != "system"]
    if not substantive:
        substantive = messages

    documents = [m.text_without_code() for m in substantive]
    full_text = "\n".join(documents)
    language = detect_language(full_text)
    keywords = tu.keyword_scores(documents, top_n=30)
    keyword_terms = [term for term, _, _ in keywords]

    assistant_or_all = {"assistant", "user", "other"}
    decisions = _collect(substantive, "decision", keyword_terms, max_items, assistant_or_all, 2.0)
    actions = _collect(substantive, "action", keyword_terms, max_items, assistant_or_all, 2.0)
    open_questions = _collect(substantive, "open_question", keyword_terms, max_items, None, 2.0)
    problems = _collect(substantive, "problem", keyword_terms, max_items, None, 2.0)
    solutions = _collect(substantive, "solution", keyword_terms, max_items, None, 2.0)
    questions = _collect_questions(substantive, max_items)

    # A sentence flagged as unresolved is not a decision, even if it also carries
    # decision cues ("we should investigate ..."). Open questions win.
    open_texts = {i.text for i in open_questions}
    decisions = [d for d in decisions if d.text not in open_texts]
    actions = [a for a in actions if a.text not in open_texts]

    topics = _build_topics(substantive, keywords, max_topics)
    summary = tu.summarize(full_text, keyword_terms, max_sentences=4, max_chars=560)
    if not summary and substantive:
        summary = " ".join(substantive[0].text_without_code().split())[:400]

    code_blocks = []
    for message in messages:
        for block in message.code_blocks():
            code_blocks.append(
                {
                    "language": block.language,
                    "lines": block.line_count,
                    "speaker": block.speaker,
                    "message_index": block.message_index,
                    "preview": "\n".join(block.code.splitlines()[:12]),
                }
            )

    return Analysis(
        title=_derive_title(conversation, keywords, language),
        summary=summary,
        stats=_stats(conversation),
        topics=topics,
        decisions=decisions,
        actions=actions,
        open_questions=open_questions,
        problems=problems,
        solutions=solutions,
        questions=questions,
        keywords=keywords[:20],
        entities=_entities(messages),
        timeline=_timeline(substantive, keyword_terms),
        code_blocks=code_blocks[:20],
        redactions=dict(redactions or {}),
        language=language,
    )
