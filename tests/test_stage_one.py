import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from notice import classify  # noqa: E402
from observe import clean  # noqa: E402
from scrub import NEVER_READ, mask  # noqa: E402


def ev(text, prev="Here is the draft."):
    return {"id": "x", "text": text, "prev_agent": prev}


class Scrub(unittest.TestCase):
    def test_keys_and_tokens_are_masked(self):
        for secret in ("sk-ant-api03-" + "a1" * 20, "ghp_" + "b2" * 15, "AKIA" + "ABCDEFGHIJ123456",
                       "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJlc2lnbmF0dXJl"):
            self.assertNotIn(secret, mask(f"use {secret} now"), secret[:6])

    def test_password_value_is_masked_but_word_kept(self):
        out = mask("password: Hunter2Secret!")
        self.assertIn("password", out)
        self.assertNotIn("Hunter2Secret", out)

    def test_contact_details_and_url_credentials(self):
        out = mask("mail me at someone@example.com or +44 20 7946 0958, db at postgres://u:pw123@host/db")
        self.assertNotIn("someone@example.com", out)
        self.assertNotIn("7946", out)
        self.assertNotIn("pw123", out)

    def test_password_said_in_words_is_masked(self):
        for text in ("the password is Kq7#rT2x!", "my pin was 123456", "token = abcd1234efgh"):
            out = mask(text)
            self.assertFalse(any(v in out for v in ("Kq7#rT2x!", "123456", "abcd1234efgh")), out)

    def test_ordinary_text_survives(self):
        text = "Cut the second paragraph to 120 words and keep the 2026 date."
        self.assertEqual(mask(text), text)

    def test_secret_files_are_never_read(self):
        for name in (".env", "a/.env.local", "auth.json", "credentials.json", "id_rsa", "server.pem"):
            self.assertTrue(NEVER_READ.search(name), name)
        self.assertFalse(NEVER_READ.search("notes/environment.md"))


class Observe(unittest.TestCase):
    def test_injected_blocks_are_removed(self):
        raw = "make it shorter<system-reminder>rules here</system-reminder> <pasted_content id='1'>a pasted doc</pasted_content>"
        self.assertEqual(clean(raw), "make it shorter")

    def test_closing_tags_with_ids_and_other_sessions(self):
        raw = 'tighten it <pasted_content id="2211">a long pasted letter</pasted_content id="2211">'
        self.assertEqual(clean(raw), "tighten it")
        self.assertEqual(clean('<cross-session-message from="x">status from another session</cross-session-message>'), "")
        self.assertEqual(clean("<send_user_message_question_reply>Yes, go ahead</send_user_message_question_reply>"), "Yes, go ahead")

    def test_masking_labels_are_not_themes(self):
        self.assertEqual(classify(ev("no, wrong one, the session [long-secret] is old"))["themes"], [])


class Notice(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(classify(ev("no, this is too long and sounds like AI"))["kind"], "correction")
        self.assertEqual(classify(ev("from now on never use em dashes"))["kind"], "standing rule")
        self.assertEqual(classify(ev("perfect, ship it"))["kind"], "approval")
        self.assertEqual(classify(ev("write a cover letter for the Toronto role", prev=""))["kind"], "request")

    def test_corrections_said_as_questions_and_nudges(self):
        self.assertEqual(classify(ev("I changed that heading on Monday, why did you put the old one back?"))["kind"], "correction")
        self.assertEqual(classify(ev("too many emojis. one at most"))["kind"], "correction")
        self.assertEqual(classify(ev("Shorter, and drop the last line"))["kind"], "correction")
        self.assertEqual(classify(ev("not the price per month. the price per order"))["kind"], "correction")
        self.assertEqual(classify(ev("try again"))["kind"], "nudge")
        self.assertEqual(classify(ev("do all that you need"))["kind"], "go-ahead")
        self.assertEqual(classify(ev("remember. these are for Isla, so make them good for him"))["kind"], "standing rule")

    def test_a_first_message_is_never_a_correction(self):
        self.assertEqual(classify(ev("no idea where to start, help me plan", prev=""))["kind"], "request")

    def test_themes_and_areas(self):
        n = classify(ev("you didn't test it, the API still returns an error"))
        self.assertIn("not checked or tested", n["themes"])
        self.assertIn("software and systems", n["areas"])


if __name__ == "__main__":
    unittest.main()
