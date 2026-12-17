"""Number-guard regression tests. The first case is the real failure from the first live run."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.guard import trim, unsupported_numbers  # noqa: E402

CTX = ("Premium monthly 8,500. Premium at Jhamsikhel costs an extra NPR 500 per month. "
       "10-session package 10,000. Registration fee 1,000. Thamel Sunday 07:00 - 19:00.")


class Guard(unittest.TestCase):
    def test_live_run_c002_invented_total_is_blocked(self):
        # qwen2.5:7b, first live run: 10,500 = 10,000 (PT package) + 500 (surcharge)
        reply = "The Premium membership at Jhamsikhel costs NPR 10,500 per month, including the branch surcharge."
        self.assertEqual(unsupported_numbers(reply, [CTX]), {10500})

    def test_total_with_parts_shown_passes(self):
        reply = "Premium is NPR 8,500 + NPR 500 Jhamsikhel surcharge = NPR 9,000 per month."
        self.assertEqual(unsupported_numbers(reply, [CTX]), set())

    def test_bare_total_without_parts_is_blocked(self):
        self.assertEqual(unsupported_numbers("Premium at Jhamsikhel is NPR 9,000 per month.", [CTX]), {9000})

    def test_devanagari_numerals_and_12h_times(self):
        self.assertEqual(unsupported_numbers("प्रिमियम रु. ८,५०० हो।", [CTX]), set())
        self.assertEqual(unsupported_numbers("Open Sunday 7:00 to 7 pm.", [CTX]), set())

    def test_invented_price_blocked(self):
        self.assertEqual(unsupported_numbers("Premium is NPR 7,999.", [CTX]), {7999})

    def test_trim_cuts_at_sentence_boundary(self):
        self.assertEqual(trim("One. Two. Three is long.", 12), "One. Two.")


if __name__ == "__main__":
    unittest.main()