import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from chatreport.analyzer import analyze, detect_language  # noqa: E402
from chatreport.parsers import parse  # noqa: E402

TRANSCRIPT = """# Cache invalidation rollout

User: Our CDN serves stale pages after every deploy. What should we do?

Assistant: The root cause is that the build emits a new asset hash but the HTML keeps a long max-age. We will switch the HTML to no-cache and keep immutable caching for hashed assets. You should add a purge step to the deploy workflow.

User: We tried that and hit an error: PurgeRateLimitExceeded from the API.

Assistant: The issue was purging per file. Fixed by purging by cache tag instead, which counts as one operation. Next, we will measure the hit ratio for a week. It is still unclear whether we need surrogate keys for the marketing pages.

User: Sounds good. Should we document this?

Assistant: Yes. I will add a runbook entry at docs/cdn-runbook.md and link it from the deploy checklist.
"""


class TestAnalyzer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analysis = analyze(parse(TRANSCRIPT, source="cache.md"))

    def test_title_from_heading(self):
        self.assertEqual(self.analysis.title, "Cache invalidation rollout")

    def test_summary_is_populated(self):
        self.assertTrue(len(self.analysis.summary) > 40)

    def test_summary_avoids_leading_question(self):
        self.assertFalse(self.analysis.summary.strip().startswith("Our CDN serves stale"))

    def test_decisions_found(self):
        joined = " ".join(d.text for d in self.analysis.decisions)
        self.assertIn("no-cache", joined)

    def test_actions_found(self):
        joined = " ".join(a.text for a in self.analysis.actions)
        self.assertIn("purge step", joined)

    def test_open_questions_found(self):
        joined = " ".join(q.text for q in self.analysis.open_questions)
        self.assertIn("surrogate keys", joined)

    def test_open_question_not_repeated_as_decision(self):
        open_texts = {q.text for q in self.analysis.open_questions}
        decision_texts = {d.text for d in self.analysis.decisions}
        self.assertEqual(open_texts & decision_texts, set())

    def test_problem_and_solution_split(self):
        problems = " ".join(p.text for p in self.analysis.problems)
        solutions = " ".join(s.text for s in self.analysis.solutions)
        self.assertIn("PurgeRateLimitExceeded", problems)
        self.assertIn("cache tag", solutions)

    def test_errors_extracted(self):
        errors = [value for value, _ in self.analysis.entities["errors"]]
        self.assertTrue(any("PurgeRateLimitExceeded" in e for e in errors))

    def test_files_extracted(self):
        files = [value for value, _ in self.analysis.entities["files"]]
        self.assertIn("docs/cdn-runbook.md", files)

    def test_questions_collected_from_user_only(self):
        self.assertTrue(self.analysis.questions)
        for question in self.analysis.questions:
            self.assertTrue(question.text.rstrip().endswith("?"))

    def test_topics_have_labels_and_coverage(self):
        self.assertTrue(self.analysis.topics)
        for topic in self.analysis.topics:
            self.assertTrue(topic.label)
            self.assertTrue(topic.message_indexes)

    def test_stats(self):
        stats = self.analysis.stats
        self.assertEqual(stats["message_count"], 6)
        self.assertEqual(stats["messages_by_role"]["user"], 3)
        self.assertEqual(stats["messages_by_role"]["assistant"], 3)
        self.assertGreater(stats["word_count"], 50)

    def test_citations_reference_real_messages(self):
        count = self.analysis.stats["message_count"]
        for insight in self.analysis.decisions + self.analysis.actions:
            self.assertTrue(0 <= insight.message_index < count)

    def test_extractive_only(self):
        """Every reported sentence must exist in the source transcript."""
        normalized = " ".join(TRANSCRIPT.split())
        for insight in self.analysis.decisions + self.analysis.problems + self.analysis.open_questions:
            self.assertIn(" ".join(insight.text.split()), normalized)

    def test_timeline_ordered(self):
        starts = [point["range"][0] for point in self.analysis.timeline]
        self.assertEqual(starts, sorted(starts))

    def test_serializable(self):
        import json

        json.dumps(self.analysis.to_dict(), ensure_ascii=False)


class TestLanguageDetection(unittest.TestCase):
    def test_english(self):
        self.assertEqual(detect_language("we should ship this on Friday"), "en")

    def test_japanese(self):
        self.assertEqual(detect_language("\u91d1\u66dc\u65e5\u306b\u30ea\u30ea\u30fc\u30b9\u3057\u307e\u3057\u3087\u3046"), "ja")

    def test_japanese_report_uses_japanese_labels(self):
        text = "\u30e6\u30fc\u30b6\u30fc: \u30d3\u30eb\u30c9\u304c\u5931\u6557\u3057\u307e\u3059\u3002\u539f\u56e0\u306f\u4f55\u3067\u3059\u304b\u3002\n\u30a2\u30b7\u30b9\u30bf\u30f3\u30c8: \u30ad\u30e3\u30c3\u30b7\u30e5\u306e\u554f\u984c\u3067\u3057\u305f\u3002\u65b9\u91dd\u3068\u3057\u3066\u3001\u30ad\u30e3\u30c3\u30b7\u30e5\u30ad\u30fc\u3092\u898b\u76f4\u3057\u307e\u3059\u3002"
        analysis = analyze(parse(text))
        self.assertEqual(analysis.language, "ja")


class TestEmptyish(unittest.TestCase):
    def test_short_chat_does_not_crash(self):
        analysis = analyze(parse("User: hi\nAssistant: hello"))
        self.assertEqual(analysis.stats["message_count"], 2)
        self.assertIsInstance(analysis.decisions, list)


if __name__ == "__main__":
    unittest.main()
