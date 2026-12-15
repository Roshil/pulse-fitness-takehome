"""Lead-extraction tests on cases NOT taken from conversations.jsonl.

The extractor was written after reading the labelled set, so its 100% there is
optimistic. These cases probe the same rules from other angles, including ones
where the right answer is "capture nothing".

    python -m unittest discover tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.leads import extract_branch, extract_name, extract_phone, leads_from_conversation  # noqa: E402
from engine.text import detect_language  # noqa: E402


class Phone(unittest.TestCase):
    def check(self, text, want, bot=None):
        got, why = extract_phone(text, bot)
        self.assertEqual(got, want, f"{text!r} -> {got} ({why})")

    def test_formats(self):
        self.check("reach me at +977-9851012345", "9851012345")
        self.check("977 980 111 2222 ma call garnus", "9801112222")
        self.check("number: 98 51 01 23 45", "9851012345")
        self.check("mero number ९७४१२३४५६७ ho", "9741234567")
        self.check("call 9851📞012📞345", "9851012345")
        self.check("office ko landline 01-5541234", "015541234")
        self.check("nine eight four one zero zero zero one one one", "9841000111")
        self.check("नौ आठ पाँच एक दुई तीन चार पाँच छ सात", "9851234567")

    def test_trailing_copula_cha_is_not_a_digit(self):
        self.check("mero number 9861234567 chha", "9861234567")

    def test_rejections(self):
        self.check("My PAN is 601234567 and invoice 9841234567", None)  # id-context prefix on the mobile
        self.check("transaction id 9812345678 failed", None)
        self.check("membership no 9801234567 expired?", None)
        self.check("I'll message 9801122334 then", None)  # the business's own WhatsApp number
        self.check("Is 01-4512300 open on Sunday?", None)  # the business landline
        self.check("price 8500 or 75000?", None)
        self.check("my number is 1234567890", None)
        self.check("98412345", None)  # too short
        self.check("98412345678", None)  # too long

    def test_echo_of_bot(self):
        self.check("ok, I'll call 9851000000", None, bot=["Our sales line is 9851000000."])

    def test_two_numbers_is_ambiguous(self):
        self.check("9841111111 or 9842222222, either works", None)


class Name(unittest.TestCase):
    def test_cases(self):
        cases = [
            ("My name is anjali tamang", "Anjali Tamang"),
            ("Hello, I am Ramesh Adhikari from Lalitpur", "Ramesh Adhikari"),
            ("I'm interested in yoga", None),
            ("I'm not sure which plan", None),
            ("mero naam sita ho", "Sita"),
            ("मेरो नाम हरि प्रसाद हो", "हरि प्रसाद"),
            ("म गीता हुँ, सोध्न चाहन्छु", "गीता"),
            ("What is the name of the Baluwatar trainer?", None),
        ]
        for text, want in cases:
            self.assertEqual(extract_name(text)[0], want, text)


class Branch(unittest.TestCase):
    def test_cases(self):
        cases = [
            ("anything near thamell?", "Thamel"),
            ("baluatar ma parking cha?", "Baluwatar"),
            ("jhamshikel ko rooftop", "Jhamsikhel"),
            ("झम्सिखेलको समय", "Jhamsikhel"),
            ("Thamel or Baluwatar, which is bigger?", None),  # two branches: do not guess
            ("Do you have a branch in Pokhara?", None),
        ]
        for text, want in cases:
            self.assertEqual(extract_branch(text)[0], want, text)


class State(unittest.TestCase):
    def test_bot_turns_never_feed_leads(self):
        hist = [{"role": "bot", "text": "Call Ram at 9851000000 at the Thamel desk"}]
        s = leads_from_conversation(hist, "ok thanks")
        self.assertEqual(s.as_dict(), {"name": None, "phone": None, "preferred_branch": None})

    def test_correction_overwrites_phone(self):
        hist = [{"role": "customer", "text": "my number is 9841111111"}, {"role": "bot", "text": "Noted."}]
        s = leads_from_conversation(hist, "sorry, it is 9841111112")
        self.assertEqual(s.phone, "9841111112")

    def test_weak_name_does_not_overwrite_strong(self):
        hist = [{"role": "customer", "text": "My name is Sunita Lama"}]
        s = leads_from_conversation(hist, "I'm Moving next month")
        self.assertEqual(s.name, "Sunita Lama")


class Language(unittest.TestCase):
    def test_cases(self):
        cases = [("What time do you open?", "en"), ("kati baje khulcha hajur?", "ne_latin"),
                 ("कति बजे खुल्छ?", "ne_deva"), ("Premium मा sauna छ?", "mixed"),
                 ("Thamel?", "en")]
        for text, want in cases:
            self.assertEqual(detect_language(text), want, text)


if __name__ == "__main__":
    unittest.main()
