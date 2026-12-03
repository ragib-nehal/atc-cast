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
        pilot = run("csa two nine six climb flight level three three zero", "pilot")
        self.assertEqual(pilot["explanation"], "The pilot of CSA 296 says: climb to flight level 330.")
        self.assertNotEqual(run("DAL 412 negative, turn left heading 090.")["status"], "explained")
        self.assertNotEqual(run("csa two nine six climb flight level three three zero the weather is nice")["status"], "explained")


if __name__ == "__main__":
    unittest.main()


class LiveTrafficCallsignTests(unittest.TestCase):
    def test_ordinary_words_before_numbers_are_not_callsigns(self):
        result = understand("hold for two two right", "unknown", "faa")
        self.assertIsNone(result["callsign"])

    def test_us_airline_names_with_spoken_digits_are_callsigns(self):
        result = understand("delta four zero five heavy cross runway two two right", "controller", "faa")
        self.assertEqual(result["callsign"]["designator"], "DAL405")

    def test_spoken_number_words_and_taxiways_are_not_callsigns(self):
        self.assertIsNone(understand("confirm clear land again for delta one eighty five", "unknown", "faa")["callsign"])
        self.assertIsNone(understand("hold short kilo echo give way to american", "unknown", "faa")["callsign"])
        written = understand("Delta 185 heavy, cleared to land runway 22R.", "controller", "faa")
        self.assertEqual(written["callsign"]["designator"], "DAL185")
        self.assertIn("runway", [c["kind"] for c in written["clauses"]])


class DirectionTests(unittest.TestCase):
    def who(self, text):
        from atc_input.understand import direction
        result = direction(understand(text, "unknown", "faa"))
        return result["speaker"], result["aircraft"]

    def test_where_the_callsign_sits_tells_who_is_talking(self):
        self.assertEqual(self.who("Delta 405 heavy, cross runway 22R."), ("controller", "DAL405"))
        self.assertEqual(self.who("cross runway 22R, Delta 405 heavy"), ("pilot", "DAL405"))
        self.assertEqual(self.who("Kennedy tower, Delta 405 heavy, ready runway 22R"), ("pilot", "DAL405"))
        self.assertEqual(self.who("yeah that's fine, Delta 405, we'll take it"), ("unknown", "DAL405"))
        self.assertEqual(self.who("hold short of runway 22R"), ("unknown", None))


class UsTaxiwayAndDesignatorTests(unittest.TestCase):
    def test_taxiway_letters_and_unknown_written_codes_are_not_aircraft(self):
        self.assertIsNone(understand("Juliet, Zulu, Hotel, hold short, 22 right.", "unknown", "faa")["callsign"])
        self.assertIsNone(understand("Tower, Bridgeport, 4759, LST2L.", "unknown", "faa")["callsign"])
        self.assertEqual(understand("DAL412, hold short runway 22R.", "unknown", "faa")["callsign"]["designator"], "DAL412")
        self.assertEqual(understand("sierra papa sierra climb flight level 100", "controller", "icao")["callsign"]["designator"], "SPS")
