import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from chatreport.redact import redact  # noqa: E402


class TestRedaction(unittest.TestCase):
    def assert_redacted(self, text, kind, original_fragment):
        clean, counts = redact(text)
        self.assertIn(kind, counts, "expected %s to be flagged in %r" % (kind, text))
        self.assertNotIn(original_fragment, clean)

    def test_openai_key(self):
        self.assert_redacted(
            "my key is sk-proj-ABCDEF1234567890abcdefGHIJ here", "openai_key", "sk-proj-ABCDEF"
        )

    def test_github_token(self):
        self.assert_redacted("token ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345", "github_token", "ghp_ABCDEF")

    def test_aws_access_key(self):
        self.assert_redacted("AKIAIOSFODNN7EXAMPLE", "aws_access_key", "AKIAIOSFODNN7EXAMPLE")

    def test_jwt(self):
        token = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFWFOEjXk"
        self.assert_redacted("Authorization " + token, "jwt", token[:20])

    def test_database_url(self):
        self.assert_redacted(
            "postgres://admin:hunter2@db.internal:5432/app", "db_url", "hunter2"
        )

    def test_private_key_block(self):
        text = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----"
        self.assert_redacted(text, "private_key", "MIIEowIBAAKCAQEA")

    def test_email(self):
        self.assert_redacted("contact alice@corp.co.jp today", "email", "alice@corp.co.jp")

    def test_example_domain_email_kept(self):
        clean, counts = redact("write to docs@example.com for details")
        self.assertIn("docs@example.com", clean)
        self.assertNotIn("email", counts)

    def test_localhost_ip_kept(self):
        clean, counts = redact("server runs on 127.0.0.1 in dev")
        self.assertIn("127.0.0.1", clean)

    def test_public_ip_redacted(self):
        self.assert_redacted("connect to 203.0.113.42 now", "ipv4", "203.0.113.42")

    def test_credit_card_luhn_valid(self):
        self.assert_redacted("card 4242424242424242 charged", "credit_card", "4242424242424242")

    def test_non_luhn_number_kept(self):
        clean, _ = redact("order id 1234567890123456 shipped")
        self.assertIn("1234567890123456", clean)

    def test_inline_secret_assignment(self):
        clean, counts = redact('api_key = "abcd1234efgh5678ijkl"')
        self.assertIn("bearer", counts)
        self.assertNotIn("abcd1234efgh5678ijkl", clean)

    def test_url_credentials(self):
        self.assert_redacted("https://user:secretpass@example.org/path", "url_credentials", "secretpass")

    def test_disabled_returns_input_unchanged(self):
        text = "key sk-proj-ABCDEF1234567890abcdefGHIJ"
        clean, counts = redact(text, enabled=False)
        self.assertEqual(clean, text)
        self.assertEqual(counts, {})

    def test_ordinary_prose_untouched(self):
        text = "We refactored the parser and shipped it on Friday."
        clean, counts = redact(text)
        self.assertEqual(clean, text)
        self.assertEqual(counts, {})


if __name__ == "__main__":
    unittest.main()
