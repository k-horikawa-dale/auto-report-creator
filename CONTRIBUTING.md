# Contributing

Thanks for taking the time. This project has one hard rule and a few soft ones.

## The hard rule: stay extractive

Every sentence in a generated report must appear verbatim in the source transcript. No
paraphrasing, no summarizing in the model's own words, no inference. `test_extractive_only`
enforces this, and a change that breaks it will not be merged regardless of how good the output
reads.

If you want fluent narrative, that belongs downstream: emit JSON and let a model write from it.

## Soft rules

- **No third-party dependencies.** Standard library only. The value of a tool that runs anywhere
  with `python3 file.py` is worth more than any single convenience library.
- **Python 3.9+.** CI runs 3.9 through 3.13.
- **Add a test with a behavior change.** Bug fixes should come with a test that fails before
  the fix.

## Running tests

```bash
python3 -m unittest discover -s skills/auto-report-creator/tests -v
```

## Common contributions

**A new input format.** Add `_parse_<source>()` in `scripts/chatreport/parsers.py`, dispatch on a
distinctive key in `parse_json_payload`, and set `source_format`. See
[references/formats.md](skills/auto-report-creator/references/formats.md).

**A new report template.** Add `render_<name>()` in `scripts/chatreport/renderers.py`, register it
in `MARKDOWN_RENDERERS` and `TEMPLATES`, and add strings to both language tables in `i18n.py`. The
CLI picks up new templates automatically. See
[references/tuning.md](skills/auto-report-creator/references/tuning.md).

**Better extraction.** Cue phrases live at the top of `scripts/chatreport/analyzer.py` as
`(regex, weight)` pairs. If a real conversation produced a report that missed something obvious,
a failing test built from that transcript is the most useful thing you can contribute.

**A new language.** Add a table to `i18n.py` and cue phrases to `analyzer.py`. `t()` falls back to
English for missing keys, so partial translations are safe to merge.

**A redaction rule.** Add it to `RULES` in `scripts/chatreport/redact.py`, most specific first, and
include a test for both the match and a plausible false positive.

## Reporting a miss

If a transcript produces a poor report, open an issue with a minimal redacted excerpt and what you
expected. Extraction quality is the whole product, so these reports are the most valuable feedback.
