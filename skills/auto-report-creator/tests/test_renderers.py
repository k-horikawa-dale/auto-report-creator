import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from chatreport.analyzer import analyze  # noqa: E402
from chatreport.parsers import parse  # noqa: E402
from chatreport.renderers import TEMPLATES, render, render_html, render_json, render_markdown  # noqa: E402

TRANSCRIPT = """# Search relevance tuning

User: Results for short queries look random. Can we improve them?

Assistant: The analyzer strips numbers before indexing, so "iphone 15" loses its year. We will switch to a custom analyzer that keeps digits. You should reindex after the mapping change.

```json
{"analyzer": {"type": "custom", "tokenizer": "standard"}}
```

User: We saw an error during reindex: MapperParsingException on the price field.

Assistant: The issue was a type mismatch. Fixed by casting price to scaled_float. Next, we will run the relevance eval set. It remains unclear whether we should enable synonyms for brand names.
"""


class RendererTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analysis = analyze(parse(TRANSCRIPT, source="search.md"))


class TestMarkdown(RendererTestBase):
    def test_every_template_renders(self):
        for template in TEMPLATES:
            with self.subTest(template=template):
                out = render_markdown(self.analysis, template)
                self.assertTrue(out.strip())
                self.assertTrue(out.endswith("\n"))

    def test_executive_has_expected_sections(self):
        out = render_markdown(self.analysis, "executive")
        for heading in ("TL;DR", "Highlights", "Key Topics", "Decisions", "Conversation Stats"):
            self.assertIn(heading, out)

    def test_technical_includes_code_and_errors(self):
        out = render_markdown(self.analysis, "technical")
        self.assertIn("Code Blocks", out)
        self.assertIn("MapperParsingException", out)

    def test_meeting_has_action_table(self):
        out = render_markdown(self.analysis, "meeting")
        self.assertIn("| # | Action Items | Owner | Status |", out)

    def test_faq_pairs_questions(self):
        out = render_markdown(self.analysis, "faq")
        self.assertIn("Questions and Answers", out)
        self.assertIn("?", out)

    def test_digest_is_compact(self):
        out = render_markdown(self.analysis, "digest")
        self.assertLess(len(out.splitlines()), 30)

    def test_front_matter(self):
        out = render_markdown(self.analysis, "executive", front_matter=True)
        self.assertTrue(out.startswith("---\n"))
        self.assertIn("title:", out)
        self.assertIn('template: "executive"', out)
        self.assertIn("tags: [", out)

    def test_unknown_template_raises(self):
        with self.assertRaises(ValueError):
            render_markdown(self.analysis, "nope")

    def test_table_cells_escape_pipes(self):
        analysis = analyze(parse("User: a | b | c pipes everywhere\nAssistant: we will use a | b format"))
        out = render_markdown(analysis, "executive")
        for line in out.splitlines():
            if line.startswith("|") and "---" not in line:
                self.assertNotIn(" | b | c", line.replace("\\|", ""))


class TestHTML(RendererTestBase):
    def test_structure(self):
        out = render_html(self.analysis)
        self.assertTrue(out.startswith("<!doctype html>"))
        self.assertIn("</html>", out)
        self.assertIn("<title>", out)
        self.assertIn('lang="en"', out)

    def test_escapes_html_in_content(self):
        analysis = analyze(parse("User: try <script>alert(1)</script> now\nAssistant: we will sanitize <b>input</b>"))
        out = render_html(analysis)
        self.assertNotIn("<script>alert(1)</script>", out)
        self.assertIn("&lt;script&gt;", out)

    def test_technical_template_adds_code(self):
        out = render_html(self.analysis, "technical")
        self.assertIn("<pre><code>", out)


class TestJSON(RendererTestBase):
    def test_round_trip(self):
        payload = json.loads(render_json(self.analysis))
        self.assertIn("summary", payload)
        self.assertIn("stats", payload)
        self.assertIsInstance(payload["topics"], list)
        self.assertIsInstance(payload["keywords"], list)

    def test_keyword_shape(self):
        payload = json.loads(render_json(self.analysis))
        for keyword in payload["keywords"]:
            self.assertEqual(set(keyword), {"term", "score", "messages"})


class TestDispatch(RendererTestBase):
    def test_render_dispatch(self):
        self.assertIn("#", render(self.analysis, "markdown"))
        self.assertIn("<html", render(self.analysis, "html"))
        self.assertIn("{", render(self.analysis, "json"))

    def test_unknown_format(self):
        with self.assertRaises(ValueError):
            render(self.analysis, "pdf")


class TestJapaneseOutput(unittest.TestCase):
    def test_labels_are_japanese(self):
        text = (
            "\u30e6\u30fc\u30b6\u30fc: \u691c\u7d22\u7d50\u679c\u306e\u7cbe\u5ea6\u304c\u4f4e\u3044\u3067\u3059\u3002\u6539\u5584\u3067\u304d\u307e\u3059\u304b\u3002\n"
            "\u30a2\u30b7\u30b9\u30bf\u30f3\u30c8: \u5f62\u614b\u7d20\u89e3\u6790\u306e\u8f9e\u66f8\u304c\u53e4\u3044\u306e\u304c\u539f\u56e0\u3067\u3057\u305f\u3002\u65b9\u91dd\u3068\u3057\u3066\u3001\u8f9e\u66f8\u3092\u66f4\u65b0\u3057\u307e\u3059\u3002\u6b21\u306e\u30b9\u30c6\u30c3\u30d7\u3068\u3057\u3066\u3001\u8a55\u4fa1\u30bb\u30c3\u30c8\u3067\u691c\u8a3c\u3057\u307e\u3059\u3002"
        )
        analysis = analyze(parse(text))
        out = render_markdown(analysis, "executive")
        self.assertIn("\u6982\u8981", out)
        self.assertIn("\u6c7a\u5b9a\u4e8b\u9805", out)


if __name__ == "__main__":
    unittest.main()
