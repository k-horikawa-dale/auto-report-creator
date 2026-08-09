# Auto Report Creator

[![CI](https://github.com/k-horikawa-dale/auto-report-creator/actions/workflows/ci.yml/badge.svg)](https://github.com/k-horikawa-dale/auto-report-creator/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen)](#)

**[English](README.md)** · [日本語](README.ja.md)

Turn a chat transcript into a report someone will actually read.

Paste a ChatGPT or Claude conversation, a Slack dump, or any text with speaker labels, and get
back an executive brief, a technical write-up, meeting minutes, a changelog, an FAQ, or a short
digest - as Markdown, HTML or JSON.

```bash
python3 skills/auto-report-creator/scripts/generate_report.py chat.md
```

No dependencies. No API keys. No network calls. Python 3.9+ and nothing else.

## Why this exists

Long AI conversations hold the reasoning behind real decisions, and that context evaporates the
moment the tab closes. Asking a model to "summarize this chat" produces fluent prose that quietly
drops the one constraint that mattered, and you cannot tell which parts were in the transcript
and which were invented.

This tool is deliberately **extractive**: every sentence in a report is copied from the source,
with a `^[message N]` citation. Nothing is paraphrased and nothing is invented. If a section is
empty, the conversation genuinely lacked that content - which is itself worth knowing.

## What you get

Feed it this:

```markdown
**User:** Our FastAPI service times out under load. Should we move the database calls to async?

**Assistant:** Yes. The blocking psycopg2 calls hold the event loop... The plan is to migrate
the repository layer first, then the routers.

**User:** Ok, we hit an error during the load test: asyncpg.exceptions.TooManyConnectionsError

**Assistant:** The issue was pool sizing per worker. Fixed by lowering max_size to 10 and
running 4 uvicorn workers. Still unclear whether pgbouncer is needed at higher traffic.
```

Get this:

```markdown
## Decisions
- The plan is to migrate the repository layer first, then the routers. ^[message 2]
- We will upgrade to 2.0 and use AsyncSession everywhere. ^[message 4]

## Next Steps
- [ ] You should add pytest-asyncio to the test suite so the async tests actually run.
- [ ] Monitor connection saturation in Grafana, and set statement_timeout.

## Open Questions
- Still unclear whether pgbouncer is needed at higher traffic. ^[message 6]
```

Or `--format html` for a standalone page with no external assets - emailable, committable as a
CI artifact, and dark mode follows the reader's system setting:

<img src="docs/example-report.png" alt="Example HTML report" width="700">

## Install

Clone it and run it:

```bash
git clone https://github.com/k-horikawa-dale/auto-report-creator.git
cd auto-report-creator
python3 skills/auto-report-creator/scripts/generate_report.py skills/auto-report-creator/assets/samples/async-migration.md
```

As a Codex skill, copy the skill folder so the agent picks it up automatically:

```bash
cp -r skills/auto-report-creator ~/.codex/skills/
```

Then just ask: *"turn this chat into a report."*

## Usage

```bash
# read from a file
generate_report.py chat.md

# read from the clipboard
pbpaste | generate_report.py -

# a technical deep dive as a standalone HTML page
generate_report.py export.json --template technical --format html --out report.html

# several artifacts at once
generate_report.py chat.txt --format markdown,json --out-dir reports/

# blog-ready Markdown with YAML front matter
generate_report.py chat.md --front-matter --out posts/retro.md
```

### Templates

| Template | Best for | Sections |
| --- | --- | --- |
| `executive` | someone who was not in the conversation | TL;DR, highlights, topics, decisions, next steps |
| `technical` | engineering handoff | problems, resolutions, commands, errors, code blocks |
| `meeting` | minutes with follow-ups | discussion timeline, decisions, action item table |
| `changelog` | release notes | changes, resolutions, files touched |
| `faq` | support and onboarding docs | question and answer pairs |
| `digest` | a Slack or email paste | title, summary, three bullet groups |

### Options

| Flag | Effect |
| --- | --- |
| `-t, --template` | report shape (default `executive`) |
| `-f, --format` | `markdown`, `html`, `json`; comma separated for several |
| `-o, --out` / `--out-dir` | write to a file or a directory |
| `--front-matter` | prepend YAML front matter for static site generators |
| `--lang en\|ja` | force output language (auto-detected otherwise) |
| `--title` | override the derived title |
| `--max-topics` / `--max-items` | control report density |
| `--stats-only` | print conversation statistics as JSON |
| `--no-redact` | disable secret and PII redaction |

## Input formats

Format is sniffed from content, not from the file extension:

- ChatGPT `conversations.json` exports, including branched edit trees
- Claude exports (`chat_messages`)
- Generic JSON: `[{role, content}]` or `{"messages": [...]}`
- JSONL, one message per line
- Text and Markdown with speaker labels: `User:`, `**Assistant:**`, `## ChatGPT`,
  `[10:31] alice:`, `ユーザー:`

Code fences are respected, so `python: 3.11` inside a snippet never becomes a speaker.

## Secrets never reach the output

Redaction runs **before** parsing, so an API key pasted mid-debug cannot leak into a report you
share. Covered: OpenAI / Anthropic / GitHub / Slack / Google / AWS / Stripe keys, JWTs, private
key blocks, database URLs with credentials, inline `api_key = "..."` assignments, emails, public
IPs, phone numbers, and credit cards.

False positives are handled with care: card numbers must pass a Luhn check, `127.0.0.1` and
`example.com` are left alone, and long order IDs survive intact.

```
$ generate_report.py chat.md
redacted 2 sensitive value(s): email, openai_key
```

## Japanese support

Language is detected from the transcript and the entire report - headings, table columns, status
labels - switches with it. Japanese cue phrases (`方針として`, `に決めました`, `未定`,
`次のステップ`) are recognized alongside English ones, and CJK text is chunked without needing a
morphological analyzer.

See [assets/samples/ja-payment-migration.md](skills/auto-report-creator/assets/samples/ja-payment-migration.md).

## Using it with an LLM

Extraction guarantees traceability but cannot write flowing narrative. For polished prose, use
the structured output as grounded input:

```bash
generate_report.py chat.md --format json --out facts.json
```

Then ask a model to write from `facts.json` and keep every fact, citation and number. The
pipeline supplies the ground truth; the model supplies the voice.

## Development

```bash
python3 -m unittest discover -s skills/auto-report-creator/tests -v
```

104 tests cover parsing, redaction, analysis, rendering and the CLI. One test asserts that every
sentence in a report appears verbatim in the source transcript - the extractive guarantee is
enforced, not just documented.

`tests/test_real_transcripts.py` holds regression cases taken from real working sessions. Running
the tool on an actual Japanese engineering chat surfaced a systematic gap: the cue phrases matched
textbook forms like `としましょう` but missed how people really write - `そちらに切り替えます`,
`ORM は使わないことにしました`, `Settled on the connection pool approach.` On that transcript the
report captured 1 decision where a human would have found 4. Fixing the cues brought it to 4 with
no new false positives on neutral sentences.

If a transcript of yours produces a report that misses something obvious, that sentence is the
most valuable thing you can contribute.

Extending it:

- new input format: [references/formats.md](skills/auto-report-creator/references/formats.md)
- new template, cue phrases, or redaction rules:
  [references/tuning.md](skills/auto-report-creator/references/tuning.md)

## License

MIT
