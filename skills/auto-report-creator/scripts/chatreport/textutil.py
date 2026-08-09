"""Tokenizing, keyword scoring and sentence splitting for EN + JA text."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, Iterable, List, Sequence, Tuple

EN_STOPWORDS = {
    "a", "about", "above", "after", "again", "all", "also", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but",
    "by", "can", "cannot", "could", "did", "do", "does", "doing", "done", "down", "during",
    "each", "else", "etc", "even", "ever", "every", "few", "for", "from", "further", "get",
    "gets", "got", "had", "has", "have", "having", "he", "her", "here", "hers", "herself",
    "him", "himself", "his", "how", "however", "i", "if", "in", "into", "is", "it", "its",
    "itself", "just", "know", "let", "like", "make", "makes", "many", "may", "me", "might",
    "more", "most", "much", "must", "my", "myself", "need", "no", "nor", "not", "now", "of",
    "off", "ok", "okay", "on", "once", "one", "only", "or", "other", "our", "ours", "out",
    "over", "own", "please", "put", "really", "right", "said", "same", "say", "see", "should",
    "since", "so", "some", "still", "such", "sure", "take", "than", "that", "the", "their",
    "theirs", "them", "themselves", "then", "there", "these", "they", "thing", "things",
    "think", "this", "those", "through", "to", "too", "try", "under", "until", "up", "us",
    "use", "used", "using", "very", "want", "was", "way", "we", "well", "were", "what",
    "when", "where", "which", "while", "who", "whom", "why", "will", "with", "would", "yes",
    "yet", "you", "your", "yours", "yourself", "thanks", "thank", "hello", "hi", "sorry",
    "actually", "basically", "maybe", "probably", "something", "anything", "everything",
    "good", "great", "nice", "sounds", "looks", "going", "does", "isn", "don", "doesn",
}

JA_STOPWORDS = {
    "\u3053\u3068", "\u3082\u306e", "\u305d\u308c", "\u3053\u308c", "\u3042\u308c", "\u3053\u306e", "\u305d\u306e", "\u3042\u306e", "\u3088\u3046", "\u305f\u3081",
    "\u5834\u5408", "\u3068\u304d", "\u307e\u3059", "\u3067\u3059", "\u3057\u305f", "\u3059\u308b", "\u3055\u308c", "\u3044\u308b", "\u3042\u308b", "\u306a\u308b",
    "\u601d\u3044", "\u601d\u3046", "\u304f\u3060\u3055\u3044", "\u3067\u304d", "\u3067\u304d\u308b", "\u3088\u308d\u3057\u304f", "\u3042\u308a\u304c\u3068\u3046", "\u306f\u3044", "\u3044\u3044\u3048",
    "\u4eca\u56de", "\u4ee5\u4e0b", "\u4ee5\u4e0a", "\u3068\u3053\u308d", "\u3068\u3044\u3046", "\u3068\u3057\u3066", "\u306b\u3064\u3044\u3066", "\u305d\u3057\u3066", "\u307e\u305f",
    "\u3067\u3082", "\u3060\u3051", "\u307b\u3057\u3044", "\u3057\u307e\u3059", "\u3067\u3057\u305f", "\u3044\u307e\u3059", "\u3044\u307e\u3057\u305f", "\u306a\u3063\u3066", "\u3044\u3063\u3066",
}

STOPWORDS = EN_STOPWORDS | JA_STOPWORDS

# Placeholders injected by redaction carry no topical meaning.
_REDACTION_PLACEHOLDER_RE = re.compile(r"\[REDACTED:[a-z_]+\]")

# Technical terms deserve a boost: they describe what the chat was actually about.
_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+#.-]*|[0-9]+(?:\.[0-9]+)+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff\u30a1-\u30f6\u30fc]{2,}")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|(?<=[\u3002\uff01\uff1f])")
_URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+")
_PATH_RE = re.compile(r"(?:(?<=\s)|^)(?:\./|/|~/)?(?:[\w.-]+/){1,}[\w.-]+\.[A-Za-z0-9]{1,8}")
_REPO_RE = re.compile(r"(?:github\.com/)([\w.-]+/[\w.-]+)")
_COMMAND_RE = re.compile(
    r"^\s*\$?\s*((?:npm|npx|pnpm|yarn|bun|pip|pip3|python|python3|node|go|cargo|rustc|"
    r"git|docker|kubectl|make|bash|sh|zsh|curl|wget|brew|apt|apt-get|terraform|gh|aws|"
    r"gcloud|psql|mysql|redis-cli|pytest|jest|vitest|ruff|black|mypy|eslint|tsc)\b[^\n|;&]*)"
)
# Errors are often quoted mid-sentence ("we hit an error: X"), not only at line start.
# CamelCase identifiers ending in a failure-ish suffix are the strongest signal.
_ERROR_RE = re.compile(
    r"(?:\b[A-Za-z_][\w.]*(?:Error|Exception|Warning|Fault|Failure|Denied|Exceeded|Timeout|"
    r"NotFound|Refused|Invalid|Conflict)\b(?::[^\n]{0,120})?"
    r"|(?:ERROR|FATAL|Traceback \(most recent call last\)|panic:|Segmentation fault)[^\n]{0,140})"
)


def tokenize(text: str) -> List[str]:
    """Lowercased latin tokens plus CJK n-gram-ish chunks, stopwords removed."""
    text = _REDACTION_PLACEHOLDER_RE.sub(" ", text)
    tokens: List[str] = []
    for match in _TOKEN_RE.finditer(text):
        token = match.group(0).lower().strip("._-+#")
        if len(token) < 2 or token in STOPWORDS or token.isdigit():
            continue
        tokens.append(token)
    for match in _CJK_RE.finditer(text):
        chunk = match.group(0)
        if chunk in JA_STOPWORDS:
            continue
        if len(chunk) <= 6:
            tokens.append(chunk)
        else:
            # Long runs are usually several terms glued together; slide a window.
            for i in range(len(chunk) - 2):
                piece = chunk[i : i + 3]
                if piece not in JA_STOPWORDS:
                    tokens.append(piece)
    return tokens


def split_sentences(text: str) -> List[str]:
    sentences: List[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        line = re.sub(r"^[-*+]\s+|^\d+[.)]\s+|^>\s+|^#{1,6}\s+", "", line)
        for part in _SENTENCE_RE.split(line):
            part = part.strip()
            if part:
                sentences.append(part)
    return sentences


def keyword_scores(documents: Sequence[str], top_n: int = 25) -> List[Tuple[str, float, int]]:
    """TF-IDF over per-message documents -> ``[(term, score, doc_frequency)]``."""
    tokenized = [tokenize(doc) for doc in documents]
    total_docs = max(1, len(tokenized))
    doc_freq: Counter = Counter()
    for tokens in tokenized:
        doc_freq.update(set(tokens))
    term_freq: Counter = Counter()
    for tokens in tokenized:
        term_freq.update(tokens)

    scored: List[Tuple[str, float, int]] = []
    for term, freq in term_freq.items():
        df = doc_freq[term]
        if freq < 2 and total_docs > 6:
            continue
        # Terms appearing in nearly every message carry little signal.
        idf = math.log((total_docs + 1) / (df + 0.5))
        score = (1 + math.log(freq)) * max(idf, 0.15)
        if len(term) >= 4:
            score *= 1.15
        scored.append((term, score, df))
    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored[:top_n]


def summarize(text: str, keywords: Iterable[str], max_sentences: int = 3, max_chars: int = 420) -> str:
    """Extractive summary: pick sentences densest in the given keywords.

    Questions are down-weighted: a summary should carry conclusions, not the
    prompts that led to them.
    """
    sentences = [s for s in split_sentences(text) if 15 <= len(s) <= 400]
    if not sentences:
        flat = " ".join(text.split())
        return flat[:max_chars].strip()
    weights: Dict[str, float] = {}
    for rank, term in enumerate(keywords):
        weights[term] = 1.0 / (1 + rank * 0.12)

    ranked: List[Tuple[float, int, str]] = []
    for position, sentence in enumerate(sentences):
        tokens = tokenize(sentence)
        if not tokens:
            continue
        score = sum(weights.get(token, 0.0) for token in tokens) / math.sqrt(len(tokens))
        score *= 1.0 + max(0.0, (12 - position) * 0.02)  # early sentences set context
        if re.search(r"[?\uff1f]\s*$", sentence):
            score *= 0.55
        ranked.append((score, position, sentence))
    if not ranked:
        return " ".join(sentences[:max_sentences])[:max_chars]

    ranked.sort(key=lambda item: -item[0])
    chosen = sorted(ranked[:max_sentences], key=lambda item: item[1])
    out: List[str] = []
    length = 0
    for _, _, sentence in chosen:
        if length + len(sentence) > max_chars and out:
            break
        out.append(sentence)
        length += len(sentence)
    return " ".join(out).strip()


def extract_urls(text: str) -> List[str]:
    return [url.rstrip(".,;:") for url in _URL_RE.findall(text)]


def extract_repos(text: str) -> List[str]:
    return [repo.rstrip("/.") for repo in _REPO_RE.findall(text)]


def extract_paths(text: str) -> List[str]:
    results = []
    for match in _PATH_RE.finditer(text):
        path = match.group(0).strip()
        if path.startswith("http") or len(path) > 120:
            continue
        results.append(path)
    return results


def extract_commands(text: str) -> List[str]:
    commands: List[str] = []
    for line in text.splitlines():
        match = _COMMAND_RE.match(line)
        if match:
            command = " ".join(match.group(1).split())
            if 3 <= len(command) <= 160:
                commands.append(command)
    return commands


def extract_errors(text: str) -> List[str]:
    errors: List[str] = []
    for match in _ERROR_RE.finditer(text):
        line = " ".join(match.group(0).split()).rstrip(".,;")
        if len(line) >= 8:
            errors.append(line)
    return errors


def title_case_term(term: str) -> str:
    if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", term):
        return term
    if term.isupper() or "." in term or "-" in term or "_" in term:
        return term
    return term[:1].upper() + term[1:]
