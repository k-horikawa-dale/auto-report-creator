# Tuning extraction quality

Contents: [how extraction works](#how-extraction-works) · [cue phrases](#cue-phrases) ·
[keywords and topics](#keywords-and-topics) · [summaries](#summaries) ·
[redaction](#redaction) · [adding a template](#adding-a-template) ·
[when extraction is not enough](#when-extraction-is-not-enough)

## How extraction works

Every bullet in a report is a sentence copied from the transcript. Sentences are scored as
`cue_score + keyword_relevance`:

- `cue_score` comes from regex families in `analyzer.py` (decision, action, open question,
  problem, solution). Matching several cues stacks the score.
- `keyword_relevance` rewards sentences dense in the conversation's top TF-IDF terms, divided
  by the square root of length so long sentences do not win automatically.

Sentences shorter than 20 or longer than 320 characters are skipped: the first are fragments,
the second are usually whole paragraphs.

Near-duplicates are removed by token overlap. Two sentences sharing more than 65% of their
tokens collapse to the higher scored one, which matters because assistants restate conclusions.

Open questions take precedence: a sentence flagged unresolved is removed from decisions and
actions, so "we should investigate X" does not read as a settled decision.

## Cue phrases

Add domain vocabulary by extending the lists at the top of `analyzer.py`. Each entry is
`(regex, weight)`; weights above 2.0 clear the default threshold on their own.

```python
DECISION_CUES = [
    (r"\bwe(?:'ll| will| should| are going to| decided to)\b", 3.0),
    (r"\bRFC accepted\b", 3.0),          # add your own
]
```

Patterns are compiled case-insensitively. Japanese cues are written as literal alternations
(`方針として`, `に決めました`) since there is no case to fold.

Raising a weight makes a section more inclusive; raising the `min_score` argument in `_collect`
makes every section stricter.

### Write cues for how people actually type

The cue lists were rebuilt after running the tool on real working sessions. The textbook forms
(`we have decided to`, `としましょう`) turned out to be rare; the sentences carrying the real
decisions used conversational forms instead:

| Missed before | Pattern class |
| --- | --- |
| `そちらに切り替えます` | switching away from an earlier plan |
| `ORM は使わないことにしました` | ruling an option out |
| `設計に改めました` | revising a design |
| `Settled on the connection pool approach.` | informal commitment |
| `Turned out to be a heartbeat timeout.` | root cause without the word "cause" |
| `The parser was dropping heading-style labels.` | bug without the word "error" |

Two lessons worth keeping when adding cues:

- **Negative decisions are decisions.** "We are not going to use the ORM" settles a question as
  firmly as choosing something does.
- **Guard against false positives explicitly.** Every cue addition should be checked against
  neutral sentences ("Here is the stack trace", "ログを貼り付けます") to confirm they stay
  unflagged. `tests/test_real_transcripts.py` includes those negative cases.

When a real transcript produces a report with an obvious gap, add the sentence to
`tests/test_real_transcripts.py` before changing any pattern. That file exists to keep cue
coverage anchored to observed language rather than imagined language.

## Keywords and topics

`textutil.keyword_scores` runs TF-IDF over per-message documents. Terms appearing in almost
every message score low, which suppresses filler. Terms of four or more characters get a 15%
bonus because technical vocabulary is usually longer than chat filler.

CJK text has no spaces, so runs of kana and kanji are chunked directly when short and split
with a sliding 3-character window when long. This is deliberately crude; it produces usable
topic labels without a morphological analyzer.

Topics group keywords by Jaccard similarity of the message sets they appear in. Terms
discussed together land in one topic. The threshold is 0.34 in `_build_topics`; lower it for
broader topics, raise it for tighter ones. Single terms mentioned once are dropped as noise.

Stopwords live in `EN_STOPWORDS` and `JA_STOPWORDS`. Add project-specific filler there when
topic labels come out generic.

## Summaries

`textutil.summarize` picks the sentences densest in top keywords, then restores their original
order so the summary reads chronologically. Questions are down-weighted to 55% because a
summary should carry conclusions rather than the prompts that produced them.

Length is bounded by both sentence count and characters; the character cap wins.

## Redaction

`redact.py` runs before parsing, so secrets never reach the analyzer or any output file. Rules
are ordered most specific first. Three rules use validation beyond the regex:

- credit cards must pass a Luhn check, so long ID numbers survive
- IPs in `_IP_ALLOWLIST` (localhost, `8.8.8.8`) are kept
- `example.com` style domains are kept, since they appear in documentation

Placeholders take the form `[REDACTED:kind]` and are stripped before tokenization so they never
become topics. Counts surface on stderr and in a report banner.

Add a rule as `(name, compiled_regex, replacement)` in `RULES`. Use `None` as the replacement
when the substitution needs a callback that preserves part of the match.

## Adding a template

1. Write `render_<name>(analysis) -> str` in `renderers.py` using the `_section`, `_bullets`
   and `_stats_table` helpers.
2. Register it in `MARKDOWN_RENDERERS` and add the name to `TEMPLATES`.
3. Add user-facing strings to both language tables in `i18n.py`; `t()` falls back to English
   for missing keys.
4. Add a case to `tests/test_renderers.py`.

The CLI reads `TEMPLATES` for its `--choices`, so no argument parsing changes are needed.

## When extraction is not enough

Extraction guarantees traceability but cannot produce flowing narrative. For polished prose,
run `--format json` and write on top of the structured result. Keep every fact, citation and
number from the JSON; the value of the pipeline is that nothing is invented.
