# Input formats

Contents: [detection order](#detection-order) · [ChatGPT export](#chatgpt-export) ·
[Claude export](#claude-export) · [generic JSON](#generic-json) · [JSONL](#jsonl) ·
[text transcripts](#text-transcripts) · [role mapping](#role-mapping) ·
[adding a parser](#adding-a-parser) · [troubleshooting](#troubleshooting)

## Detection order

`parsers.parse()` sniffs the input rather than trusting the file extension:

1. If the text starts with `[` or `{`, try `json.loads` and dispatch on structure.
2. If that fails, try JSONL (one object per line, malformed lines skipped).
3. Otherwise fall back to the text transcript parser.

A parse that yields zero non-empty messages raises `ParseError`, which the CLI turns into an
actionable hint rather than a traceback.

## ChatGPT export

`conversations.json` stores each chat as a `mapping` of node id to node. Nodes form a tree,
because edited messages create branches. The parser walks from the node with no `parent`,
following `children` breadth-first, and falls back to `create_time` ordering when the root is
not discoverable.

Content lives at `message.content.parts` and may hold non-string entries for images and tool
calls; `_flatten_content` reduces those to text or `[image]`.

A top-level array of these objects is treated as many conversations and merged in order, with
`meta["conversation_count"]` recording how many.

## Claude export

Recognized by the `chat_messages` key. Each entry uses `sender` (`human` / `assistant`) and
`created_at`. Content may be a string or a list of typed blocks.

## Generic JSON

Either a bare array of message objects, or an object holding one under `messages`,
`conversation`, `items`, `turns`, `history` or `log`.

Field names are matched loosely:

| Concept | Accepted keys |
| --- | --- |
| role | `role`, `author`, `speaker`, `from`, `sender`, `name`, `user` |
| content | `content`, `text`, `message`, `body`, `value`, `parts` |
| time | `create_time`, `timestamp`, `created_at`, `time`, `ts`, `date` |

Timestamps accept epoch seconds, epoch milliseconds (values above 1e11 are divided by 1000),
and ISO 8601 strings including a trailing `Z`.

## JSONL

One JSON object per line. Unparseable lines are skipped rather than aborting the run, which
matters for logs with interleaved non-JSON output.

## Text transcripts

A line starts a new turn when it matches a speaker pattern:

```
User: ...
**Assistant:** ...
**Assistant**: ...
## ChatGPT
[10:31] alice: ...
Assistant (2024-05-01): ...
- bob: ...
ユーザー: ...
```

Guards that prevent false positives:

- Lines inside fenced code blocks never start a turn, so `python: 3.11` in a snippet is safe.
- Labels in `_NON_SPEAKER_LABELS` (`Note`, `Output`, `Error`, `Summary`, `例`, `注意`, ...) are
  rejected.
- An unknown label with no formatting cue must look like a short proper name, so prose such as
  `One caveat: ...` stays part of the previous message.
- Speaker names are capped at 5 words.

A leading `# Heading` becomes the conversation title when it is not itself a speaker line.

## Role mapping

`normalize_role` folds labels into `user`, `assistant`, `system`, `tool` or `other`. It covers
English (`human`, `gpt`, `copilot`, `model`), Japanese (`ユーザー`, `アシスタント`, `回答`), and
prefix matches such as `ChatGPT said`. Unknown names keep their original text in
`Message.author` while the role becomes `other`, so a Slack dump still reports per-person
statistics.

System messages are excluded from analysis but still counted in statistics.

## Adding a parser

1. Write `_parse_<source>(payload) -> Conversation` in `parsers.py`.
2. Dispatch on a distinctive key inside `parse_json_payload`, before the generic branches.
3. Set `source_format` so reports show where the data came from.
4. Add a fixture-backed test in `tests/test_parsers.py`.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| One giant message | No speaker labels detected | Add `User:` / `Assistant:` prefixes, or convert to JSON |
| Prose split into fake turns | A line looks like `Name: text` | Add the label to `_NON_SPEAKER_LABELS` |
| Empty report sections | No cue phrases in the chat | Expected for exploratory chats; see `references/tuning.md` |
| `no messages with content found` | Content under an unrecognized key | Extend `_CONTENT_KEYS` |
