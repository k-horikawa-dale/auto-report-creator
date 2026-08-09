"""Render an Analysis into Markdown / HTML / JSON reports.

Templates
---------
``executive``  one-page brief for stakeholders
``technical``  engineering deep dive with code, commands and errors
``meeting``    minutes style: decisions, actions, open questions
``changelog``  release-note style grouped by change
``faq``        question and answer pairs mined from the chat
``digest``     compact bullet digest for chat/email sharing
"""

from __future__ import annotations

import datetime as _dt
import html
import json
from typing import Any, Callable, Dict, List, Optional

from .analyzer import Analysis, Insight
from .i18n import t

TEMPLATES = ("executive", "technical", "meeting", "changelog", "faq", "digest")


# --------------------------------------------------------------------------- #
# markdown helpers
# --------------------------------------------------------------------------- #
def _esc_md(text: str) -> str:
    return text.replace("|", "\\|")


def _bullets(items: List[Insight], language: str, cite: bool = True) -> List[str]:
    if not items:
        return ["- _%s_" % t(language, "no_items")]
    lines = []
    for item in items:
        suffix = " ^[%s %d]" % (t(language, "message_no"), item.message_index + 1) if cite else ""
        lines.append("- %s%s" % (item.text, suffix))
    return lines


def _checkboxes(items: List[Insight], language: str) -> List[str]:
    if not items:
        return ["- _%s_" % t(language, "no_items")]
    return ["- [ ] %s" % item.text for item in items]


def _section(title: str, body: List[str], level: int = 2) -> List[str]:
    if not body:
        return []
    return ["%s %s" % ("#" * level, title), ""] + body + [""]


def _stats_table(analysis: Analysis, language: str) -> List[str]:
    stats = analysis.stats
    rows = [
        (t(language, "messages"), str(stats.get("message_count", 0))),
        (t(language, "words"), "{:,}".format(stats.get("word_count", 0))),
    ]
    roles = stats.get("messages_by_role") or {}
    if roles:
        rows.append(
            (
                t(language, "participants"),
                ", ".join("%s (%d)" % (role, count) for role, count in sorted(roles.items())),
            )
        )
    if stats.get("duration_minutes"):
        rows.append(
            (t(language, "duration"), "%s %s" % (stats["duration_minutes"], t(language, "minutes")))
        )
    if stats.get("code_block_count"):
        rows.append(
            (
                t(language, "code"),
                "%d (%d %s)" % (stats["code_block_count"], stats.get("code_line_count", 0), t(language, "lines")),
            )
        )
    languages = stats.get("code_languages") or {}
    if languages:
        rows.append((t(language, "language"), ", ".join(languages.keys())))

    table = ["| %s | %s |" % (t(language, "metric"), t(language, "value")), "| --- | --- |"]
    table += ["| %s | %s |" % (_esc_md(k), _esc_md(v)) for k, v in rows]
    return table


def _entity_section(analysis: Analysis, key: str, label: str, limit: int = 8, code: bool = False) -> List[str]:
    items = analysis.entities.get(key) or []
    if not items:
        return []
    lines = []
    for value, count in items[:limit]:
        text = "`%s`" % value if code else value
        lines.append("- %s%s" % (text, " (x%d)" % count if count > 1 else ""))
    return _section(label, lines, level=3)


def _front_matter(analysis: Analysis, extra: Optional[Dict[str, Any]] = None) -> List[str]:
    payload: Dict[str, Any] = {
        "title": analysis.title,
        "date": _dt.date.today().isoformat(),
        "language": analysis.language,
        "messages": analysis.stats.get("message_count", 0),
        "tags": [term for term, _, _ in analysis.keywords[:6]],
    }
    if extra:
        payload.update(extra)
    lines = ["---"]
    for key, value in payload.items():
        if isinstance(value, list):
            lines.append("%s: [%s]" % (key, ", ".join(json.dumps(v, ensure_ascii=False) for v in value)))
        elif isinstance(value, str):
            lines.append("%s: %s" % (key, json.dumps(value, ensure_ascii=False)))
        else:
            lines.append("%s: %s" % (key, value))
    lines += ["---", ""]
    return lines


def _header(analysis: Analysis, language: str) -> List[str]:
    meta = []
    stats = analysis.stats
    if stats.get("source"):
        meta.append("%s: `%s`" % (t(language, "source"), stats["source"]))
    meta.append("%s: %s" % (t(language, "generated"), _dt.datetime.now().strftime("%Y-%m-%d %H:%M")))
    meta.append("%s: %d" % (t(language, "messages"), stats.get("message_count", 0)))
    if stats.get("duration_minutes"):
        meta.append("%s: %s%s" % (t(language, "duration"), stats["duration_minutes"], t(language, "minutes")))
    return ["# %s" % analysis.title, "", "_%s_" % " · ".join(meta), ""]


def _redaction_note(analysis: Analysis, language: str) -> List[str]:
    if not analysis.redactions:
        return []
    total = sum(analysis.redactions.values())
    kinds = ", ".join(sorted(analysis.redactions))
    return ["> %s (%d: %s)" % (t(language, "redacted_note"), total, kinds), ""]


# --------------------------------------------------------------------------- #
# templates
# --------------------------------------------------------------------------- #
def render_executive(analysis: Analysis) -> str:
    lang = analysis.language
    out = _header(analysis, lang) + _redaction_note(analysis, lang)
    out += _section(t(lang, "tldr"), [analysis.summary or "-"])

    highlights: List[str] = []
    for insight in (analysis.decisions or [])[:3]:
        highlights.append("- **%s** %s" % (t(lang, "decisions"), insight.text))
    for insight in (analysis.solutions or [])[:2]:
        highlights.append("- **%s** %s" % (t(lang, "solutions"), insight.text))
    for insight in (analysis.open_questions or [])[:2]:
        highlights.append("- **%s** %s" % (t(lang, "open_questions"), insight.text))
    out += _section(t(lang, "highlights"), highlights or ["- _%s_" % t(lang, "no_items")])

    if analysis.topics:
        rows = ["| %s | %s | %s |" % (t(lang, "topic"), t(lang, "summary"), t(lang, "mentions")), "| --- | --- | --- |"]
        for topic in analysis.topics:
            rows.append(
                "| %s | %s | %d |"
                % (_esc_md(topic.label), _esc_md(topic.summary or "-"), len(topic.message_indexes))
            )
        out += _section(t(lang, "key_topics"), rows)

    out += _section(t(lang, "decisions"), _bullets(analysis.decisions, lang))
    out += _section(t(lang, "next_steps"), _checkboxes(analysis.actions, lang))
    out += _section(t(lang, "open_questions"), _bullets(analysis.open_questions, lang))
    out += _section(t(lang, "stats"), _stats_table(analysis, lang))
    return "\n".join(out).rstrip() + "\n"


def render_technical(analysis: Analysis) -> str:
    lang = analysis.language
    out = _header(analysis, lang) + _redaction_note(analysis, lang)
    out += _section(t(lang, "summary"), [analysis.summary or "-"])

    if analysis.topics:
        body: List[str] = []
        for topic in analysis.topics:
            body.append("### %s" % topic.label)
            body.append("")
            body.append(topic.summary or "-")
            body.append("")
            body.append(
                "_%s: %s_" % (t(lang, "keywords"), ", ".join("`%s`" % term for term in topic.terms))
            )
            body.append("")
        out += _section(t(lang, "key_topics"), body)

    out += _section(t(lang, "problems"), _bullets(analysis.problems, lang))
    out += _section(t(lang, "solutions"), _bullets(analysis.solutions, lang))
    out += _section(t(lang, "decisions"), _bullets(analysis.decisions, lang))
    out += _section(t(lang, "action_items"), _checkboxes(analysis.actions, lang))
    out += _section(t(lang, "open_questions"), _bullets(analysis.open_questions, lang))

    reference_body: List[str] = []
    for key, label, code in (
        ("errors", t(lang, "errors"), True),
        ("commands", t(lang, "commands"), True),
        ("files", t(lang, "files"), True),
        ("repos", t(lang, "repositories"), True),
        ("urls", t(lang, "links"), False),
    ):
        reference_body += _entity_section(analysis, key, label, code=code)
    if reference_body:
        out += _section(t(lang, "references"), reference_body)

    if analysis.code_blocks:
        body = []
        for block in analysis.code_blocks[:5]:
            body.append(
                "**%s** · %s %d · %s %d"
                % (
                    block["language"],
                    t(lang, "lines"),
                    block["lines"],
                    t(lang, "message_no"),
                    block["message_index"] + 1,
                )
            )
            body.append("")
            body.append("```%s" % block["language"])
            body.append(block["preview"])
            body.append("```")
            body.append("")
        out += _section(t(lang, "code"), body)

    out += _section(t(lang, "stats"), _stats_table(analysis, lang))
    return "\n".join(out).rstrip() + "\n"


def render_meeting(analysis: Analysis) -> str:
    lang = analysis.language
    out = _header(analysis, lang) + _redaction_note(analysis, lang)
    out += _section(t(lang, "summary"), [analysis.summary or "-"])

    if analysis.timeline:
        body = []
        for point in analysis.timeline:
            body.append(
                "- **%s** (%s %d-%d): %s"
                % (
                    point["label"],
                    t(lang, "message_no"),
                    point["range"][0] + 1,
                    point["range"][1] + 1,
                    point["summary"] or "-",
                )
            )
        out += _section(t(lang, "agenda"), body)

    out += _section(t(lang, "decisions"), _bullets(analysis.decisions, lang))

    if analysis.actions:
        rows = [
            "| # | %s | %s | %s |" % (t(lang, "action_items"), t(lang, "owner"), t(lang, "status")),
            "| --- | --- | --- | --- |",
        ]
        for i, action in enumerate(analysis.actions, 1):
            rows.append("| %d | %s | %s | %s |" % (i, _esc_md(action.text), _esc_md(action.speaker), t(lang, "todo")))
        out += _section(t(lang, "action_items"), rows)
    else:
        out += _section(t(lang, "action_items"), ["- _%s_" % t(lang, "no_items")])

    out += _section(t(lang, "open_questions"), _bullets(analysis.open_questions, lang))
    out += _section(t(lang, "stats"), _stats_table(analysis, lang))
    return "\n".join(out).rstrip() + "\n"


def render_changelog(analysis: Analysis) -> str:
    lang = analysis.language
    out = _header(analysis, lang) + _redaction_note(analysis, lang)
    out += _section(t(lang, "summary"), [analysis.summary or "-"])

    groups = (
        (t(lang, "changelog"), analysis.decisions),
        (t(lang, "solutions"), analysis.solutions),
        (t(lang, "problems"), analysis.problems),
        (t(lang, "next_steps"), analysis.actions),
        (t(lang, "open_questions"), analysis.open_questions),
    )
    for label, items in groups:
        if items:
            out += _section(label, ["- %s" % item.text for item in items])

    files = analysis.entities.get("files") or []
    if files:
        out += _section(t(lang, "files"), ["- `%s`" % value for value, _ in files[:10]])
    return "\n".join(out).rstrip() + "\n"


def render_faq(analysis: Analysis) -> str:
    lang = analysis.language
    out = _header(analysis, lang) + _redaction_note(analysis, lang)
    out += _section(t(lang, "summary"), [analysis.summary or "-"])

    body: List[str] = []
    answers = {i.message_index: i for i in analysis.solutions + analysis.decisions}
    for question in analysis.questions:
        body.append("### %s" % question.text)
        body.append("")
        answer = None
        for index in sorted(answers):
            if index > question.message_index:
                answer = answers[index]
                break
        body.append(answer.text if answer else "_%s_" % t(lang, "no_items"))
        body.append("")
    out += _section(t(lang, "faq"), body or ["- _%s_" % t(lang, "no_items")])
    return "\n".join(out).rstrip() + "\n"


def render_digest(analysis: Analysis) -> str:
    lang = analysis.language
    lines = ["**%s**" % analysis.title, "", analysis.summary or "-", ""]
    for label, items, limit in (
        (t(lang, "decisions"), analysis.decisions, 3),
        (t(lang, "action_items"), analysis.actions, 3),
        (t(lang, "open_questions"), analysis.open_questions, 2),
    ):
        if items:
            lines.append("**%s**" % label)
            lines += ["- %s" % item.text for item in items[:limit]]
            lines.append("")
    stats = analysis.stats
    lines.append(
        "_%s %d · %s %s_"
        % (
            t(lang, "messages"),
            stats.get("message_count", 0),
            t(lang, "keywords"),
            ", ".join(term for term, _, _ in analysis.keywords[:5]),
        )
    )
    return "\n".join(lines).rstrip() + "\n"


MARKDOWN_RENDERERS: Dict[str, Callable[[Analysis], str]] = {
    "executive": render_executive,
    "technical": render_technical,
    "meeting": render_meeting,
    "changelog": render_changelog,
    "faq": render_faq,
    "digest": render_digest,
}


def render_markdown(analysis: Analysis, template: str = "executive", front_matter: bool = False) -> str:
    if template not in MARKDOWN_RENDERERS:
        raise ValueError("unknown template %r (expected one of %s)" % (template, ", ".join(TEMPLATES)))
    body = MARKDOWN_RENDERERS[template](analysis)
    if front_matter:
        return "\n".join(_front_matter(analysis, {"template": template})) + body
    return body


def render_json(analysis: Analysis, indent: int = 2) -> str:
    return json.dumps(analysis.to_dict(), ensure_ascii=False, indent=indent) + "\n"


# --------------------------------------------------------------------------- #
# HTML
# --------------------------------------------------------------------------- #
_HTML_CSS = """
:root { color-scheme: light dark; --fg:#12151a; --muted:#5b6472; --bg:#ffffff;
  --card:#f6f8fa; --line:#e3e8ef; --accent:#2f6feb; }
@media (prefers-color-scheme: dark) { :root { --fg:#e6edf3; --muted:#9aa7b5;
  --bg:#0d1117; --card:#161b22; --line:#26303b; --accent:#589bff; } }
* { box-sizing: border-box; }
body { margin:0; padding:2.5rem 1.25rem; background:var(--bg); color:var(--fg);
  font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","Hiragino Sans",
  "Noto Sans JP",Roboto,sans-serif; }
main { max-width: 52rem; margin: 0 auto; }
h1 { font-size: 2rem; line-height:1.2; margin:0 0 .5rem; letter-spacing:-.02em; }
h2 { font-size: 1.25rem; margin:2.25rem 0 .75rem; padding-bottom:.35rem;
  border-bottom:1px solid var(--line); }
h3 { font-size: 1.02rem; margin:1.5rem 0 .5rem; }
.meta { color:var(--muted); font-size:.875rem; margin-bottom:2rem; }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(8.5rem,1fr)); gap:.75rem; }
.card { background:var(--card); border:1px solid var(--line); border-radius:.6rem; padding:.85rem 1rem; }
.card .n { font-size:1.5rem; font-weight:650; letter-spacing:-.02em; }
.card .l { color:var(--muted); font-size:.8rem; }
ul { padding-left:1.15rem; } li { margin:.3rem 0; }
table { border-collapse:collapse; width:100%; font-size:.925rem; }
th,td { text-align:left; padding:.55rem .6rem; border-bottom:1px solid var(--line); vertical-align:top; }
th { color:var(--muted); font-weight:600; }
code { background:var(--card); border:1px solid var(--line); border-radius:.3rem;
  padding:.08em .35em; font-size:.875em; }
pre { background:var(--card); border:1px solid var(--line); border-radius:.5rem;
  padding:.9rem 1rem; overflow-x:auto; }
pre code { background:none; border:none; padding:0; }
.tag { display:inline-block; background:var(--card); border:1px solid var(--line);
  border-radius:999px; padding:.15rem .6rem; margin:.15rem .25rem .15rem 0; font-size:.8rem; }
.bar { height:.4rem; background:var(--accent); border-radius:999px; opacity:.85; }
.note { border-left:3px solid var(--accent); background:var(--card);
  padding:.6rem .9rem; border-radius:0 .4rem .4rem 0; color:var(--muted); font-size:.9rem; }
.timeline { list-style:none; padding-left:0; }
.timeline li { border-left:2px solid var(--line); padding:0 0 .9rem 1rem; margin:0; }
.timeline b { display:block; }
footer { margin-top:3rem; color:var(--muted); font-size:.8rem;
  border-top:1px solid var(--line); padding-top:1rem; }
"""


def _h(text: Any) -> str:
    return html.escape(str(text), quote=True)


def _html_list(items: List[Insight], language: str) -> str:
    if not items:
        return '<p class="meta">%s</p>' % _h(t(language, "no_items"))
    return "<ul>%s</ul>" % "".join("<li>%s</li>" % _h(i.text) for i in items)


def render_html(analysis: Analysis, template: str = "executive") -> str:
    lang = analysis.language
    stats = analysis.stats

    cards = [
        (stats.get("message_count", 0), t(lang, "messages")),
        ("{:,}".format(stats.get("word_count", 0)), t(lang, "words")),
        (len(analysis.decisions), t(lang, "decisions")),
        (len(analysis.actions), t(lang, "action_items")),
    ]
    if stats.get("code_block_count"):
        cards.append((stats["code_block_count"], t(lang, "code")))
    if stats.get("duration_minutes"):
        cards.append(("%s%s" % (stats["duration_minutes"], t(lang, "minutes")), t(lang, "duration")))

    parts: List[str] = [
        "<!doctype html>",
        '<html lang="%s"><head><meta charset="utf-8">' % _h(lang),
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>%s</title>" % _h(analysis.title),
        "<style>%s</style></head><body><main>" % _HTML_CSS,
        "<h1>%s</h1>" % _h(analysis.title),
        '<p class="meta">%s · %s %d</p>'
        % (
            _h(_dt.datetime.now().strftime("%Y-%m-%d %H:%M")),
            _h(t(lang, "messages")),
            stats.get("message_count", 0),
        ),
    ]

    if analysis.redactions:
        parts.append('<p class="note">%s</p>' % _h(t(lang, "redacted_note")))

    parts.append('<div class="cards">')
    for value, label in cards:
        parts.append('<div class="card"><div class="n">%s</div><div class="l">%s</div></div>' % (_h(value), _h(label)))
    parts.append("</div>")

    parts.append("<h2>%s</h2><p>%s</p>" % (_h(t(lang, "summary")), _h(analysis.summary or "-")))

    if analysis.topics:
        parts.append("<h2>%s</h2>" % _h(t(lang, "key_topics")))
        peak = max((len(x.message_indexes) for x in analysis.topics), default=1) or 1
        parts.append("<table><tr><th>%s</th><th>%s</th><th>%s</th></tr>" % (
            _h(t(lang, "topic")), _h(t(lang, "summary")), _h(t(lang, "mentions"))))
        for topic in analysis.topics:
            width = max(6, int(100 * len(topic.message_indexes) / peak))
            parts.append(
                "<tr><td><b>%s</b></td><td>%s</td><td>%d<div class=\"bar\" style=\"width:%d%%\"></div></td></tr>"
                % (_h(topic.label), _h(topic.summary or "-"), len(topic.message_indexes), width)
            )
        parts.append("</table>")

    for label, items in (
        (t(lang, "decisions"), analysis.decisions),
        (t(lang, "action_items"), analysis.actions),
        (t(lang, "problems"), analysis.problems),
        (t(lang, "solutions"), analysis.solutions),
        (t(lang, "open_questions"), analysis.open_questions),
    ):
        if items or label in (t(lang, "decisions"), t(lang, "action_items")):
            parts.append("<h2>%s</h2>%s" % (_h(label), _html_list(items, lang)))

    if analysis.timeline:
        parts.append("<h2>%s</h2><ul class=\"timeline\">" % _h(t(lang, "timeline")))
        for point in analysis.timeline:
            parts.append(
                "<li><b>%s</b><span class=\"meta\">%s %d-%d</span><div>%s</div></li>"
                % (
                    _h(point["label"]),
                    _h(t(lang, "message_no")),
                    point["range"][0] + 1,
                    point["range"][1] + 1,
                    _h(point["summary"] or "-"),
                )
            )
        parts.append("</ul>")

    if analysis.keywords:
        parts.append("<h2>%s</h2><div>" % _h(t(lang, "keywords")))
        parts += ['<span class="tag">%s</span>' % _h(term) for term, _, _ in analysis.keywords[:18]]
        parts.append("</div>")

    if template == "technical":
        for key, label in (("errors", t(lang, "errors")), ("commands", t(lang, "commands")), ("files", t(lang, "files"))):
            items = analysis.entities.get(key) or []
            if items:
                parts.append(
                    "<h3>%s</h3><ul>%s</ul>"
                    % (_h(label), "".join("<li><code>%s</code></li>" % _h(v) for v, _ in items[:10]))
                )
        for block in analysis.code_blocks[:3]:
            parts.append(
                "<h3>%s · %s</h3><pre><code>%s</code></pre>"
                % (_h(t(lang, "code")), _h(block["language"]), _h(block["preview"]))
            )

    parts.append(
        "<footer>%s · chatreport %s</footer></main></body></html>"
        % (_h(t(lang, "generated")), _h(_dt.date.today().isoformat()))
    )
    return "\n".join(parts) + "\n"


def render(analysis: Analysis, fmt: str = "markdown", template: str = "executive", front_matter: bool = False) -> str:
    if fmt in ("markdown", "md"):
        return render_markdown(analysis, template, front_matter)
    if fmt == "html":
        return render_html(analysis, template)
    if fmt == "json":
        return render_json(analysis)
    raise ValueError("unknown format %r (expected markdown, html or json)" % fmt)
