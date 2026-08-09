import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from chatreport.cli import main  # noqa: E402

TRANSCRIPT = """# Queue backpressure

User: The worker pool falls behind during peak hours. What should we change?

Assistant: The consumers acknowledge before processing, so retries never happen. We will move the ack after the handler returns. You should also set prefetch to 10 per worker.

User: We hit an error after that: ChannelClosedException under load.

Assistant: The issue was a heartbeat timeout. Fixed by raising the heartbeat interval to 60s. Next, we will add a dead letter queue. It is still unclear how many workers we need at 3x traffic.
"""


class CLITestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="chatreport-test-")
        self.chat_path = os.path.join(self.tmp, "chat.md")
        with open(self.chat_path, "w", encoding="utf-8") as handle:
            handle.write(TRANSCRIPT)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, argv, stdin_text=None):
        out, err = io.StringIO(), io.StringIO()
        original_stdin = sys.stdin
        if stdin_text is not None:
            sys.stdin = io.StringIO(stdin_text)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                code = main(argv)
        finally:
            sys.stdin = original_stdin
        return code, out.getvalue(), err.getvalue()


class TestCLI(CLITestCase):
    def test_default_run_writes_markdown_to_stdout(self):
        code, out, _ = self.run_cli([self.chat_path])
        self.assertEqual(code, 0)
        self.assertIn("# Queue backpressure", out)
        self.assertIn("## TL;DR", out)

    def test_stdin(self):
        code, out, _ = self.run_cli(["-"], stdin_text=TRANSCRIPT)
        self.assertEqual(code, 0)
        self.assertIn("Decisions", out)

    def test_all_templates_exit_zero(self):
        for template in ("executive", "technical", "meeting", "changelog", "faq", "digest"):
            with self.subTest(template=template):
                code, out, _ = self.run_cli([self.chat_path, "--template", template])
                self.assertEqual(code, 0)
                self.assertTrue(out.strip())

    def test_out_file(self):
        target = os.path.join(self.tmp, "nested", "report.md")
        code, _, err = self.run_cli([self.chat_path, "--out", target])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(target))
        self.assertIn("wrote", err)

    def test_out_dir_multiple_formats(self):
        outdir = os.path.join(self.tmp, "reports")
        code, _, _ = self.run_cli([self.chat_path, "--format", "markdown,json,html", "--out-dir", outdir])
        self.assertEqual(code, 0)
        written = sorted(os.listdir(outdir))
        self.assertEqual(len(written), 3)
        self.assertTrue(any(name.endswith(".json") for name in written))

    def test_out_with_multiple_formats_is_rejected(self):
        code, _, err = self.run_cli([self.chat_path, "--format", "markdown,json", "--out", "x.md"])
        self.assertEqual(code, 2)
        self.assertIn("--out-dir", err)

    def test_unknown_format_rejected(self):
        code, _, err = self.run_cli([self.chat_path, "--format", "pdf"])
        self.assertEqual(code, 2)
        self.assertIn("unknown format", err)

    def test_stats_only_emits_json(self):
        code, out, _ = self.run_cli([self.chat_path, "--stats-only"])
        self.assertEqual(code, 0)
        stats = json.loads(out)
        self.assertEqual(stats["message_count"], 4)

    def test_title_override(self):
        code, out, _ = self.run_cli([self.chat_path, "--title", "Custom Title"])
        self.assertEqual(code, 0)
        self.assertIn("# Custom Title", out)

    def test_language_override(self):
        code, out, _ = self.run_cli([self.chat_path, "--lang", "ja"])
        self.assertEqual(code, 0)
        self.assertIn("\u6c7a\u5b9a\u4e8b\u9805", out)

    def test_redaction_reported_on_stderr(self):
        secret_path = os.path.join(self.tmp, "secret.md")
        with open(secret_path, "w", encoding="utf-8") as handle:
            handle.write("User: key is sk-proj-ABCDEF1234567890abcdefGHIJ\nAssistant: rotate it now")
        code, out, err = self.run_cli([secret_path])
        self.assertEqual(code, 0)
        self.assertIn("redacted", err)
        self.assertNotIn("sk-proj-ABCDEF", out)

    def test_no_redact_flag(self):
        secret_path = os.path.join(self.tmp, "secret.md")
        with open(secret_path, "w", encoding="utf-8") as handle:
            handle.write("User: key is sk-proj-ABCDEF1234567890abcdefGHIJ\nAssistant: rotate it now")
        code, out, _ = self.run_cli([secret_path, "--no-redact", "--format", "json"])
        self.assertEqual(code, 0)
        self.assertIn("sk-proj-ABCDEF", out)

    def test_empty_input_errors(self):
        empty = os.path.join(self.tmp, "empty.md")
        with open(empty, "w", encoding="utf-8") as handle:
            handle.write("   \n")
        code, _, err = self.run_cli([empty])
        self.assertEqual(code, 2)
        self.assertIn("empty", err)

    def test_missing_file_errors(self):
        code, _, err = self.run_cli([os.path.join(self.tmp, "nope.md")])
        self.assertEqual(code, 2)
        self.assertIn("cannot read input", err)

    def test_unlabeled_text_warns_but_succeeds(self):
        weird = os.path.join(self.tmp, "weird.md")
        with open(weird, "w", encoding="utf-8") as handle:
            handle.write("Just a wall of notes with no speaker labels at all.\nSecond line here.\n")
        code, out, err = self.run_cli([weird])
        self.assertEqual(code, 0)
        self.assertIn("no speaker labels detected", err)
        self.assertTrue(out.strip())

    def test_unparseable_json_gives_hint(self):
        weird = os.path.join(self.tmp, "weird.json")
        with open(weird, "w", encoding="utf-8") as handle:
            handle.write('{"unrelated": {"nested": 1}}')
        code, _, err = self.run_cli([weird])
        self.assertEqual(code, 1)
        self.assertIn("hint:", err)

    def test_front_matter_flag(self):
        code, out, _ = self.run_cli([self.chat_path, "--front-matter"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("---\n"))


if __name__ == "__main__":
    unittest.main()
