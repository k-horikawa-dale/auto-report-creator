import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from chatreport.parsers import ParseError, parse  # noqa: E402


class TestTextParser(unittest.TestCase):
    def test_plain_labels(self):
        conversation = parse("User: hello there\nAssistant: hi, how can I help?")
        self.assertEqual(len(conversation), 2)
        self.assertEqual([m.role for m in conversation.messages], ["user", "assistant"])

    def test_bold_label_variants(self):
        text = "**User:** first\n\n**Assistant**: second\n\n__User__: third"
        conversation = parse(text)
        self.assertEqual(len(conversation), 3)
        self.assertEqual(conversation.messages[1].content, "second")

    def test_heading_labels_and_title(self):
        text = "# My chat\n\n## User\nquestion here\n\n## Assistant\nanswer here"
        conversation = parse(text)
        self.assertEqual(conversation.title, "My chat")
        self.assertEqual(len(conversation), 2)

    def test_timestamped_labels(self):
        conversation = parse("[10:31] alice: standup notes\n[10:32] bob: sounds good")
        self.assertEqual(len(conversation), 2)
        self.assertEqual(conversation.messages[0].author, "alice")

    def test_japanese_labels(self):
        conversation = parse("\u30e6\u30fc\u30b6\u30fc: \u8cea\u554f\u3067\u3059\n\u30a2\u30b7\u30b9\u30bf\u30f3\u30c8: \u56de\u7b54\u3067\u3059")
        self.assertEqual([m.role for m in conversation.messages], ["user", "assistant"])

    def test_code_fence_does_not_split_turns(self):
        text = (
            "User: check this\n"
            "```yaml\n"
            "python: 3.11\n"
            "note: not a speaker\n"
            "```\n"
            "Assistant: looks fine"
        )
        conversation = parse(text)
        self.assertEqual(len(conversation), 2)
        self.assertIn("python: 3.11", conversation.messages[0].content)

    def test_prose_colon_is_not_a_speaker(self):
        text = "User: here is context\nOne important caveat: the cache is cold\nAssistant: understood"
        conversation = parse(text)
        self.assertEqual(len(conversation), 2)
        self.assertIn("caveat", conversation.messages[0].content)

    def test_non_speaker_labels_rejected(self):
        text = "User: run it\nOutput: 42\nError: none\nAssistant: good"
        conversation = parse(text)
        self.assertEqual(len(conversation), 2)

    def test_empty_input_raises(self):
        with self.assertRaises(ParseError):
            parse("   \n  ")


class TestJSONParsers(unittest.TestCase):
    def test_simple_role_content_array(self):
        payload = json.dumps([
            {"role": "user", "content": "why is the build slow?"},
            {"role": "assistant", "content": "the cache key changes every run"},
        ])
        conversation = parse(payload)
        self.assertEqual(conversation.source_format, "json")
        self.assertEqual(len(conversation), 2)

    def test_messages_wrapper_with_title(self):
        payload = json.dumps({
            "title": "Build times",
            "messages": [
                {"role": "user", "content": "hello"},
                {"role": "assistant", "content": "hi there"},
            ],
        })
        conversation = parse(payload)
        self.assertEqual(conversation.title, "Build times")

    def test_chatgpt_mapping_tree_order(self):
        payload = json.dumps({
            "title": "Export",
            "mapping": {
                "root": {"id": "root", "message": None, "parent": None, "children": ["a"]},
                "a": {
                    "id": "a", "parent": "root", "children": ["b"],
                    "message": {
                        "author": {"role": "user"}, "create_time": 1700000000,
                        "content": {"content_type": "text", "parts": ["first question"]},
                    },
                },
                "b": {
                    "id": "b", "parent": "a", "children": [],
                    "message": {
                        "author": {"role": "assistant"}, "create_time": 1700000600,
                        "content": {"content_type": "text", "parts": ["first answer"]},
                    },
                },
            },
        })
        conversation = parse(payload)
        self.assertEqual(conversation.source_format, "chatgpt-export")
        self.assertEqual(conversation.messages[0].content, "first question")
        self.assertEqual(conversation.messages[1].role, "assistant")
        self.assertEqual(conversation.messages[1].timestamp, 1700000600)

    def test_claude_export(self):
        payload = json.dumps({
            "name": "Claude chat",
            "chat_messages": [
                {"sender": "human", "text": "ping", "created_at": "2024-05-01T10:00:00Z"},
                {"sender": "assistant", "text": "pong", "created_at": "2024-05-01T10:01:00Z"},
            ],
        })
        conversation = parse(payload)
        self.assertEqual(conversation.source_format, "claude-export")
        self.assertEqual([m.role for m in conversation.messages], ["user", "assistant"])

    def test_jsonl(self):
        payload = "\n".join([
            json.dumps({"role": "user", "content": "one"}),
            "not json at all",
            json.dumps({"role": "assistant", "content": "two"}),
        ])
        conversation = parse(payload)
        self.assertEqual(conversation.source_format, "jsonl")
        self.assertEqual(len(conversation), 2)

    def test_millisecond_timestamps_normalized(self):
        payload = json.dumps([{"role": "user", "content": "hi", "timestamp": 1700000000000}])
        conversation = parse(payload)
        self.assertEqual(conversation.messages[0].timestamp, 1700000000)


class TestMessageHelpers(unittest.TestCase):
    def test_code_block_extraction(self):
        conversation = parse("Assistant: see below\n```python\nprint(1)\nprint(2)\n```\ndone")
        blocks = conversation.messages[0].code_blocks()
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].language, "python")
        self.assertEqual(blocks[0].line_count, 2)

    def test_text_without_code(self):
        conversation = parse("Assistant: intro\n```js\nvar x = 1;\n```\noutro")
        text = conversation.messages[0].text_without_code()
        self.assertNotIn("var x", text)
        self.assertIn("outro", text)


if __name__ == "__main__":
    unittest.main()
