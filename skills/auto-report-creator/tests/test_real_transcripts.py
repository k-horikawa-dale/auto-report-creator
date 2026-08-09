"""Regression tests built from real conversations.

Each case here comes from an actual chat log where the analyzer missed something a
human reader would have picked out. Add a case whenever a real transcript produces a
report with an obvious gap - these are worth more than synthetic examples because
they encode how people actually write.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from chatreport.analyzer import _cue_score, analyze  # noqa: E402
from chatreport.parsers import parse  # noqa: E402


class TestJapaneseDecisionCues(unittest.TestCase):
    """Real Japanese decisions rarely end in the textbook \u300c\u3068\u3057\u307e\u3057\u3087\u3046\u300d form."""

    DECISIONS = [
        # "we're switching to that approach"
        "\u65b0\u898f\u4f5c\u6210\u3088\u308a\u65e2\u5b58\u3078\u306e1\u884c\u8ffd\u52a0\u306e\u307b\u3046\u304c\u63a1\u629e\u3055\u308c\u3084\u3059\u3044\u306e\u3067\u3001\u305d\u3061\u3089\u306b\u5207\u308a\u66ff\u3048\u307e\u3059\u3002",
        # "we revised the design to fail loudly"
        "\u7121\u610f\u5473\u306a\u30ec\u30dd\u30fc\u30c8\u304c\u9ed9\u3063\u3066\u51fa\u308b\u306e\u306f\u5bb3\u306a\u306e\u3067\u3001\u660e\u793a\u7684\u306b\u30a8\u30e9\u30fc\u3092\u8fd4\u3059\u8a2d\u8a08\u306b\u6539\u3081\u307e\u3057\u305f\u3002",
        # "we'll go with the connection pool"
        "\u30b3\u30cd\u30af\u30b7\u30e7\u30f3\u30d7\u30fc\u30eb\u3092\u4f7f\u3046\u65b9\u5411\u3067\u9032\u3081\u307e\u3059\u3002",
        # "we decided not to use the ORM"
        "ORM \u306f\u4f7f\u308f\u306a\u3044\u3053\u3068\u306b\u3057\u307e\u3057\u305f\u3002",
        # "we ended up choosing asyncpg"
        "\u6700\u7d42\u7684\u306b asyncpg \u3092\u9078\u3073\u307e\u3057\u305f\u3002",
    ]

    NON_DECISIONS = [
        "\u3053\u306e\u90e8\u5206\u306f\u3088\u304f\u5206\u304b\u308a\u307e\u305b\u3093\u3002",
        "\u30c6\u30b9\u30c8\u304c\u5931\u6557\u3057\u3066\u3044\u307e\u3059\u3002",
        "\u3042\u308a\u304c\u3068\u3046\u3054\u3056\u3044\u307e\u3059\u3002",
    ]

    def test_decision_cues_fire(self):
        for sentence in self.DECISIONS:
            with self.subTest(sentence=sentence):
                self.assertGreaterEqual(
                    _cue_score(sentence, "decision"), 2.0,
                    "expected a decision cue in: %s" % sentence,
                )

    def test_non_decisions_stay_quiet(self):
        for sentence in self.NON_DECISIONS:
            with self.subTest(sentence=sentence):
                self.assertLess(_cue_score(sentence, "decision"), 2.0)


class TestJapaneseActionCues(unittest.TestCase):
    ACTIONS = [
        # "we'll make it handle the pattern"
        "\u592a\u5b57\u30de\u30fc\u30ab\u30fc\u306e\u5185\u5074\u306b\u30b3\u30ed\u30f3\u304c\u5165\u308b\u30d1\u30bf\u30fc\u30f3\u306b\u5bfe\u5fdc\u3055\u305b\u307e\u3059\u3002",
        # "please rotate the key"
        "\u30ad\u30fc\u3092\u30ed\u30fc\u30c6\u30fc\u30b7\u30e7\u30f3\u3057\u3066\u304f\u3060\u3055\u3044\u3002",
        # "I'll add it to the runbook"
        "\u30e9\u30f3\u30d6\u30c3\u30af\u306b\u8ffd\u8a18\u3057\u3066\u304a\u304d\u307e\u3059\u3002",
        # "this needs to be verified in staging"
        "\u30b9\u30c6\u30fc\u30b8\u30f3\u30b0\u3067\u691c\u8a3c\u3059\u308b\u5fc5\u8981\u304c\u3042\u308a\u307e\u3059\u3002",
    ]

    def test_action_cues_fire(self):
        for sentence in self.ACTIONS:
            with self.subTest(sentence=sentence):
                self.assertGreaterEqual(
                    _cue_score(sentence, "action"), 2.0,
                    "expected an action cue in: %s" % sentence,
                )


class TestJapaneseProblemSolutionCues(unittest.TestCase):
    def test_problem_cues(self):
        for sentence in (
            "\u30d1\u30fc\u30b5\u30fc\u304c `**User:**` \u5f62\u5f0f\u3092\u53d6\u308a\u3053\u307c\u3057\u3066\u3044\u307e\u3057\u305f\u3002",
            "\u30d3\u30eb\u30c9\u304c\u901a\u3089\u306a\u304f\u306a\u3063\u3066\u3044\u307e\u3059\u3002",
        ):
            with self.subTest(sentence=sentence):
                self.assertGreaterEqual(_cue_score(sentence, "problem"), 2.0)

    def test_solution_cues(self):
        for sentence in (
            "\u539f\u56e0\u306f\u30b5\u30f3\u30c9\u30dc\u30c3\u30af\u30b9\u306e\u906e\u65ad\u3067\u3057\u305f\u3002",
            "\u4fee\u6b63\u3057\u307e\u3057\u305f\u3002",
        ):
            with self.subTest(sentence=sentence):
                self.assertGreaterEqual(_cue_score(sentence, "solution"), 2.0)


class TestEnglishConversationalCues(unittest.TestCase):
    """People rarely write "we have decided to"; they write "settled on"."""

    DECISIONS = [
        "Settled on the connection pool approach.",
        "Switching to OIDC instead of long-lived secrets.",
        "We are not going to use the ORM.",
        "That is the approach we took in the end.",
        "We ruled out pgbouncer for now.",
    ]

    ACTIONS = [
        "Let us add a runbook entry for this.",
        "Worth adding a test for that case.",
        "Needs a follow-up before the release.",
    ]

    PROBLEMS = [
        "The parser was dropping heading-style labels.",
        "The build no longer passes.",
        "Requests are timing out under load.",
    ]

    SOLUTIONS = [
        "Turned out to be a heartbeat timeout.",
        "That did the trick.",
        "Works after lowering the pool size.",
    ]

    NON_DECISIONS = [
        "I am not sure what causes this.",
        "Thanks, that is helpful.",
        "Here is the stack trace.",
    ]

    def _assert_all(self, sentences, kind):
        for sentence in sentences:
            with self.subTest(sentence=sentence, kind=kind):
                self.assertGreaterEqual(
                    _cue_score(sentence, kind), 2.0,
                    "expected a %s cue in: %s" % (kind, sentence),
                )

    def test_decisions(self):
        self._assert_all(self.DECISIONS, "decision")

    def test_actions(self):
        self._assert_all(self.ACTIONS, "action")

    def test_problems(self):
        self._assert_all(self.PROBLEMS, "problem")

    def test_solutions(self):
        self._assert_all(self.SOLUTIONS, "solution")

    def test_no_false_decisions(self):
        for sentence in self.NON_DECISIONS:
            with self.subTest(sentence=sentence):
                self.assertLess(_cue_score(sentence, "decision"), 2.0)


SESSION = """# \u30b9\u30ad\u30eb\u4f5c\u6210\u30bb\u30c3\u30b7\u30e7\u30f3

**\u30e6\u30fc\u30b6\u30fc:** \u30c1\u30e3\u30c3\u30c8\u5c65\u6b74\u3092\u6295\u3052\u305f\u3089\u81ea\u52d5\u30ec\u30dd\u30fc\u30c8\u751f\u6210\u3067\u304d\u308b\u30b9\u30ad\u30eb\u3092\u4f5c\u6210\u3057\u3066\u307b\u3057\u3044\u3002

**\u30a2\u30b7\u30b9\u30bf\u30f3\u30c8:** \u4f9d\u5b58\u30bc\u30ed\u306ePython\u30d1\u30a4\u30d7\u30e9\u30a4\u30f3\u3068\u3057\u3066\u5b9f\u88c5\u3057\u307e\u3059\u3002parse\u3001redact\u3001analyze\u3001render \u306e4\u6bb5\u69cb\u6210\u3067\u9032\u3081\u307e\u3059\u3002

**\u30a2\u30b7\u30b9\u30bf\u30f3\u30c8:** \u30d1\u30fc\u30b5\u30fc\u304c\u898b\u51fa\u3057\u5f62\u5f0f\u3092\u53d6\u308a\u3053\u307c\u3057\u3066\u3044\u307e\u3057\u305f\u3002\u592a\u5b57\u30de\u30fc\u30ab\u30fc\u306e\u5185\u5074\u306b\u30b3\u30ed\u30f3\u304c\u5165\u308b\u30d1\u30bf\u30fc\u30f3\u306b\u5bfe\u5fdc\u3055\u305b\u307e\u3059\u3002

**\u30a2\u30b7\u30b9\u30bf\u30f3\u30c8:** \u5f53\u521d\u306f\u65b0\u898f\u30b3\u30ec\u30af\u30b7\u30e7\u30f3\u3092\u4f5c\u308b\u60f3\u5b9a\u3067\u3057\u305f\u304c\u3001\u65e2\u5b58\u306e\u3082\u306e\u304c\u3042\u308a\u307e\u3057\u305f\u3002\u30ec\u30d3\u30e5\u30fc\u8ca0\u8377\u304c\u5c0f\u3055\u304f\u63a1\u629e\u3055\u308c\u3084\u3059\u3044\u306e\u3067\u3001\u305d\u3061\u3089\u306b\u5207\u308a\u66ff\u3048\u307e\u3059\u3002

**\u30a2\u30b7\u30b9\u30bf\u30f3\u30c8:** \u7121\u610f\u5473\u306a\u30ec\u30dd\u30fc\u30c8\u304c\u9ed9\u3063\u3066\u51fa\u308b\u306e\u306f\u5bb3\u306a\u306e\u3067\u3001\u660e\u793a\u7684\u306b\u30a8\u30e9\u30fc\u3092\u8fd4\u3059\u8a2d\u8a08\u306b\u6539\u3081\u307e\u3057\u305f\u3002\u307e\u3060\u672a\u5b9a\u306a\u306e\u306f\u3001\u30d6\u30ed\u30b0\u8a18\u4e8b\u306e\u63b2\u8f09\u5148\u3067\u3059\u3002
"""


class TestRealSessionEndToEnd(unittest.TestCase):
    """The full pipeline on a real Japanese working session."""

    @classmethod
    def setUpClass(cls):
        cls.analysis = analyze(parse(SESSION, source="session.md"))

    def test_language_is_japanese(self):
        self.assertEqual(self.analysis.language, "ja")

    def test_pivot_decision_is_captured(self):
        """The most consequential decision in the chat must not be dropped."""
        joined = " ".join(d.text for d in self.analysis.decisions)
        self.assertIn("\u5207\u308a\u66ff\u3048\u307e\u3059", joined)

    def test_design_change_is_captured(self):
        joined = " ".join(
            i.text for i in self.analysis.decisions + self.analysis.solutions
        )
        self.assertIn("\u6539\u3081\u307e\u3057\u305f", joined)

    def test_open_question_is_captured(self):
        joined = " ".join(q.text for q in self.analysis.open_questions)
        self.assertIn("\u672a\u5b9a", joined)

    def test_problem_is_captured(self):
        joined = " ".join(p.text for p in self.analysis.problems)
        self.assertIn("\u53d6\u308a\u3053\u307c\u3057", joined)

    def test_report_stays_extractive(self):
        normalized = " ".join(SESSION.split())
        for insight in (
            self.analysis.decisions
            + self.analysis.actions
            + self.analysis.problems
            + self.analysis.open_questions
        ):
            self.assertIn(" ".join(insight.text.split()), normalized)


if __name__ == "__main__":
    unittest.main()
