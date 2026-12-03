"""Clause-level understanding: spans, unmatched words, flags, and when a full explanation is allowed."""

import unittest

from atc_input.explain import explain
from atc_input.understand import combine, understand

SPEECH = [{"avg_logprob": -0.2, "no_speech_prob": 0.01}]


def kinds(text, role="controller", phraseology="icao"):
    return [c["kind"] for c in understand(text, role, phraseology)["clauses"]]


class UnderstandTests(unittest.TestCase):
    def test_every_clause_keeps_the_exact_words_it_came_from(self):
        text = "sky travel one zero three four climb flight level one six zero contact one two zero decimal two seven five good bye"
        result = understand(text, "controller")
        self.assertTrue(result["complete"])
        for clause in result["clauses"]:
            self.assertEqual(text[slice(*clause["span"])], clause["words"])
        self.assertEqual([c["kind"] for c in result["clauses"]], ["callsign", "altitude", "contact", "farewell"])
        contact = result["clauses"][2]
        self.assertEqual((contact["frequency"], contact["line"]), ("120.275", "Contact on 120.275"))

    def test_off_script_talk_is_listed_not_interpreted(self):
        result = understand("austrian three two five golf the weather in vienna is lovely today", "controller")
        self.assertFalse(result["complete"])
        self.assertEqual(result["unmatched"][0]["words"], "the weather in vienna is lovely today")

    def test_problems_are_flagged_in_their_own_words(self):
        result = understand("mayday mayday mayday csa eight two seven engine failure", "pilot")
        self.assertEqual([f["words"] for f in result["flags"]], ["mayday mayday mayday", "engine failure"])
        squawk = understand("csa five six zero squawk seven seven zero zero", "controller")
        self.assertTrue(any("general emergency" in f["line"] for f in squawk["flags"]))
        hidden = understand("DAL 412 contact tower, expect delays, mayday.", "controller")
        self.assertTrue(hidden["flags"])

    def test_bare_altitudes_need_a_unit_outside_us_phraseology(self):
        self.assertIn("unclear", kinds("DAL 412 descend to 4000."))
        self.assertIn("altitude", kinds("Delta 412 descend and maintain 4,000.", phraseology="faa"))

    def test_a_full_explanation_needs_every_word_a_controller_and_no_flags(self):
        def run(text, role="controller"):
            return combine(explain(text, role, SPEECH), understand(text, role), role)

        multi = run("csa two nine six praha radar contact climb flight level three three zero proceed direct to pepik")
        self.assertEqual(multi["status"], "explained")
        self.assertEqual(multi["explanation"], "The controller tells CSA 296: praha Radar: radar contact, the controller now "
                         "sees the aircraft on radar; climb to flight level 330; fly directly to PEPIK.")
        self.assertEqual(run("csa two nine six climb flight level three three zero", "pilot")["status"], "unsupported")
        self.assertNotEqual(run("DAL 412 negative, turn left heading 090.")["status"], "explained")
        self.assertNotEqual(run("csa two nine six climb flight level three three zero the weather is nice")["status"], "explained")


if __name__ == "__main__":
    unittest.main()
