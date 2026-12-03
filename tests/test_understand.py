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
        self.assertEqual(self.who("yeah that's fine, Delta 405, we'll take it"), ("pilot", "DAL405"))  # "we'll": first person
        self.assertEqual(self.who("hold short of runway 22R"), ("controller", None))  # an instruction: content cue


class UsTaxiwayAndDesignatorTests(unittest.TestCase):
    def test_taxiway_letters_and_unknown_written_codes_are_not_aircraft(self):
        self.assertIsNone(understand("Juliet, Zulu, Hotel, hold short, 22 right.", "unknown", "faa")["callsign"])
        self.assertIsNone(understand("Tower, Bridgeport, 4759, LST2L.", "unknown", "faa")["callsign"])
        self.assertEqual(understand("DAL412, hold short runway 22R.", "unknown", "faa")["callsign"]["designator"], "DAL412")
        self.assertEqual(understand("sierra papa sierra climb flight level 100", "controller", "icao")["callsign"]["designator"], "SPS")


class SurfaceMovementTests(unittest.TestCase):
    def explain_live(self, text):
        from atc_input.explain import explain
        from atc_input.understand import combine, direction
        role = direction(understand(text, "unknown", "faa"))["speaker"]
        return role, combine(explain(text, role, [], "faa"), understand(text, role, "faa"), role)

    def test_taxi_instructions_are_explained_with_taxiway_letters(self):
        role, result = self.explain_live("JetBlue 58, hotel hold short of runway 22 right.")
        self.assertEqual(role, "controller")
        self.assertEqual(result["explanation"], "The controller tells JetBlue 58: taxiway H; hold short of runway 22R.")
        _, route = self.explain_live("Endeavor 1596, taxi via bravo, alpha 8, hold short of kilo.")
        self.assertEqual(route["explanation"], "The controller tells Endeavor 1596: taxi via B, A8; hold short of taxiway K.")

    def test_tower_information_and_partial_frequencies_keep_their_values(self):
        _, landing = self.explain_live("American 1185, Kennedy Tower, number 2, wind 200 at 10, runway 22 left, cleared to land.")
        self.assertEqual(landing["explanation"], "The controller tells American 1185: number 2 in sequence; "
                                                 "wind from 200° at 10 knots; runway 22L; cleared to land.")
        _, monitor = self.explain_live("Delta 972 heavy, follow the company, cross runway 22 right, monitor ground point niner.")
        self.assertIn("monitor Ground (frequency ending .9)", monitor["explanation"])

    def test_a_pilot_readback_is_the_pilots_words(self):
        role, result = self.explain_live("Hotel, hold short, 22 right, Endeavor 5296.")
        self.assertEqual(role, "pilot")
        self.assertEqual(result["explanation"], "The pilot of Endeavor 5296 says: taxiway H; hold short of runway 22R.")
        _, ils = self.explain_live("Tower, American 1185, ILS 22 left.")
        self.assertEqual(ils["explanation"], "The pilot of American 1185 says: ILS approach, runway 22L.")


class TurnAndReadableTests(unittest.TestCase):
    def test_model_turn_marks_split_a_clip_into_speakers(self):
        from atc_input.understand import turns
        text = "Tower, American 1185, ILS 22 left.! 1185, Kennedy Tower, number 2, cleared to land."
        self.assertEqual([text[a:b] for a, b in turns(text)],
                         ["Tower, American 1185, ILS 22 left.", "1185, Kennedy Tower, number 2, cleared to land."])
        self.assertEqual(turns("Delta 405, cross runway 22R."), [(0, 28)])

    def test_taxiways_read_as_letters_but_airline_names_stay(self):
        from atc_input.understand import readable
        text = "Delta 1596, taxi via bravo, alpha 8, hold short of kilo."
        self.assertEqual(readable(text, understand(text, "controller", "faa")), "Delta 1596, taxi via B, A8, hold short of K.")


class LiveTurnTests(unittest.TestCase):
    def test_registration_callsigns_are_not_taxiways(self):
        result = understand("84 bravo lima, use caution for numerous targets", "unknown", "faa")
        self.assertEqual(result["callsign"]["written"], "84BL")
        self.assertIsNone(result["callsign"]["designator"])
        self.assertFalse(any(c.get("taxiways") for c in result["clauses"]))
        medevac = understand("Medevac 347 Mike Tango, remain west of runway 22 right at all times.", "unknown", "faa")
        self.assertEqual(medevac["callsign"]["written"], "Medevac 347MT")
        self.assertIn("Remain west of runway 22R at all times", [c["line"] for c in medevac["clauses"]])

    def test_a_new_callsign_or_station_call_starts_a_new_turn(self):
        from atc_input.understand import turns
        text = "Good day, 4 bravo lima. Delta 1387, contact tower 123.9."
        self.assertEqual([text[a:b] for a, b in turns(text)], ["Good day, 4 bravo lima.", "Delta 1387, contact tower 123.9."])
        readback = "Cross runway 22 right, Delta 405. Delta 405, monitor ground."
        self.assertEqual(len(turns(readback)), 2)
        one = "Delta 405, cross runway 22 right. Then monitor ground."
        self.assertEqual(len(turns(one)), 1)


class ContactShorthandTests(unittest.TestCase):
    def test_short_frequencies_only_after_contact(self):
        contact = understand("Delta 1387, contact tower 1239.", "controller", "faa")
        self.assertIn("Contact Tower on 123.9", [c["line"] for c in contact["clauses"]])
        flight = understand("1185, Kennedy Tower, number 2.", "controller", "faa")
        self.assertNotIn("frequency", [c["kind"] for c in flight["clauses"]])
        caution = understand("84 bravo lima, use caution for numerous targets", "controller", "faa")
        self.assertIn("Caution: numerous targets", [c["line"] for c in caution["clauses"]])
        self.assertNotIn("reason", [c["kind"] for c in caution["clauses"]])


class ContentCueTests(unittest.TestCase):
    def who(self, text):
        from atc_input.understand import direction
        d = direction(understand(text, "unknown", "faa"))
        return d["speaker"], d["rule"]

    def test_instructions_suggest_the_controller_and_requests_the_pilot(self):
        self.assertEqual(self.who("Exit via hotel, hold short of runway 22 right."), ("controller", "content_cue_unverified"))
        self.assertEqual(self.who("22 left, cleared to land."), ("controller", "content_cue_unverified"))
        self.assertEqual(self.who("We're ready at hotel, request runway 22 right."), ("pilot", "content_cue_unverified"))
        self.assertEqual(self.who("Okay, thanks."), ("unknown", "phrasing_rule_unverified"))
        self.assertEqual(self.who("Delta 405, cross runway 22R.")[0], "controller")
