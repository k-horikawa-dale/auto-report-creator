---
name: auto-report-creator
description: Turn a chat transcript into a structured report - executive brief, technical deep dive, meeting minutes, changelog, FAQ or short digest - as Markdown, HTML or JSON. Use when the user pastes or points to a conversation log (ChatGPT/Claude export, JSON, JSONL, Slack/Discord dump, or plain text with speaker labels) and asks to summarize it, write it up, extract decisions or action items, produce meeting notes, or generate a report or handoff document from a chat.
---

# Auto Report Creator

Convert raw chat logs into reports that a human can act on. The pipeline is deterministic
Python with no third-party dependencies: parse -> redact -> analyze -> render.

## Quick start

```bash
# from a file, default executive brief in Markdown
python3 scripts/generate_report.py chat.md

# from the clipboard or a pipe
pbpaste | python3 scripts/generate_report.py -

# a technical write-up as HTML
python3 scripts/generate_report.py export.json --template technical --format html --out report.html

# several artifacts at once
python3 scripts/generate_report.py chat.txt --format markdown,json --out-dir reports/
```

Always run the script rather than re-deriving the analysis by hand. It is faster, repeatable,
and it redacts secrets before anything is written.

## Choosing a template

| Template | Use it when the user wants | Leading sections |
| --- | --- | --- |
| `executive` (default) | a one-page brief for someone who was not there | TL;DR, highlights, topics, decisions, next steps |
| `technical` | an engineering write-up or handoff | topics, problems, resolutions, commands, errors, code |
| `meeting` | minutes with owners and follow-ups | discussion timeline, decisions, action item table |
| `changelog` | release notes or a "what changed" summary | changes, resolutions, files touched |
| `faq` | onboarding or support documentation | question and answer pairs |
| `digest` | a short paste for Slack or email | title, summary, three bullet groups |

When the request is ambiguous, use `executive`. When the chat is mostly debugging, prefer
`technical`. When it reads like a planning discussion between people, prefer `meeting`.

## Key options

- `--format markdown,html,json` - comma separated; `--out-dir` is required for more than one
- `--front-matter` - prepend YAML front matter, for a static site or blog post
- `--lang en|ja` - force output language; otherwise detected from the transcript
- `--title "..."` - override the derived title
- `--max-topics N`, `--max-items N` - control report density
- `--stats-only` - emit conversation statistics as JSON without writing a report
- `--no-redact` - disable secret and PII redaction (only when the user explicitly asks)

## Workflow

1. Get the transcript onto disk or into a pipe. For pasted text, write it to a temporary file
   first so the run is reproducible.
2. Pick a template from the table above based on what the user will do with the output.
3. Run the script. Check stderr: it reports how many sensitive values were redacted.
4. Read the generated report before handing it over. If a section is empty, the cues were not
   present in the chat - say so instead of inventing content.
5. Offer the file path, and show the summary inline when the report is short.

## Interpreting the output

The analyzer is extractive: every sentence in the report comes from the transcript. It never
paraphrases or invents. This makes the output verifiable but means quality tracks the source.

- Empty `Decisions` or `Action Items` usually means the chat was exploratory. That is a real
  finding worth reporting.
- `^[message N]` citations point at the message index, so claims stay traceable.
- When the user wants prose that flows better than extraction allows, use the generated JSON
  (`--format json`) as grounded input and write the narrative on top of it. Keep the facts.

## Supported inputs

ChatGPT `conversations.json`, Claude exports, generic JSON (`[{role, content}]` or
`{"messages": [...]}`), JSONL, and text transcripts with speaker labels such as `User:`,
`**Assistant:**`, `## ChatGPT`, `[10:31] alice:`, or Japanese equivalents.

For format details, edge cases and how to extend the parsers, read
[references/formats.md](references/formats.md).
For tuning extraction quality and adding cue phrases, read
[references/tuning.md](references/tuning.md).

## Verifying changes

After editing anything under `scripts/`, run the test suite:

```bash
python3 -m unittest discover -s tests -v
```
