import unittest

from atc_input.explain import explain

SPEECH = [{"avg_logprob": -0.3, "no_speech_prob": 0.01}]


class ExplanationTests(unittest.TestCase):
    def test_flight_level_from_raw_transcript(self):
        text = " CSA 827 descend to flight level one two zero."
        result = explain(text, "controller", SPEECH)
        self.assertEqual(result["status"], "explained")
        self.assertEqual(result["explanation"], "The controller tells CSA 827 to descend to flight level 120.")
        command = result["commands"][0]
        self.assertEqual((command["action"], command["unit"], command["value"]), ("descend", "flight_level", 120))
        start, end = command["value_span"]
        self.assertEqual(text[start:end], "one two zero")

    def test_turn_and_altitude_qualifier_preserve_meaning(self):
        turn = explain("DAL412, turn left heading zero niner zero.", "controller", SPEECH)
        self.assertEqual(turn["commands"][0]["direction"], "left")
        self.assertIn("090°", turn["explanation"])
        altitude = explain("DAL 412 descend and maintain 4,000 feet.", "controller", SPEECH)
        self.assertEqual(altitude["commands"][0]["unit"], "feet")
        self.assertTrue(altitude["commands"][0]["maintain_after"])
        self.assertIn("4,000 feet and stay there", altitude["explanation"])

    def test_withholds_unclear_or_unsupported_output(self):
        cases = [
            ("DAL 412 descend to 4000.", "controller", SPEECH, "uncertain"),
            ("DAL 412 fly heading 460.", "controller", SPEECH, "uncertain"),
            ("DAL 412 fly heading 090.", "mixed", SPEECH, "uncertain"),
            ("DAL 412 fly heading 090.", "pilot", SPEECH, "unsupported"),
            ("Level 394 climb to flight level 330.", "controller", SPEECH, "uncertain"),
            ("DAL 412 fly heading 090.", "controller", [{"avg_logprob": float("nan")}], "uncertain"),
            ("DAL 412 descend to 4000 feet, contact departure.", "controller", SPEECH, "unsupported"),
            ("DAL 412 climb flight level 300 and turn left heading 120.", "controller", SPEECH, "uncertain"),
            ("DAL 412 negative, turn left heading 090.", "controller", SPEECH, "unsupported"),
            ("DAL 412 contact tower.", "controller", SPEECH, "unsupported"),
            ("", "controller", [], "uncertain"),
        ]
        for transcript, role, scores, status in cases:
            with self.subTest(transcript=transcript, role=role):
                result = explain(transcript, role, scores)
                self.assertEqual(result["status"], status)
                self.assertIsNone(result["explanation"])
                self.assertEqual(result["commands"], [])

    def test_us_phraseology_maps_spoken_airlines_and_keeps_the_raw_callsign(self):
        text = "Delta 412, descend and maintain 4,000."
        result = explain(text, "controller", SPEECH, "faa")
        self.assertEqual(result["status"], "explained")
        self.assertEqual(result["callsign"]["raw"], "Delta 412")
        self.assertEqual(result["callsign"]["designator"], "DAL412")
        start, end = result["callsign"]["span"]
        self.assertEqual(text[start:end], "Delta 412")
        self.assertEqual(result["explanation"], "The controller tells Delta 412 to descend to 4,000 feet and stay there.")
        command = result["commands"][0]
        self.assertEqual((command["unit"], command["value"], command["value_raw"]), ("feet", 4000, "4,000"))
        speedbird = explain("Speedbird 115 descend and maintain flight level 240.", "controller", SPEECH, "faa")
        self.assertEqual(speedbird["callsign"]["designator"], "BAW115")

    def test_us_phraseology_still_withholds_doubtful_values(self):
        for text in ("Delta 412 descend and maintain 40.", "Delta 412 descend and maintain 4,050.",
                     "Delta 412 descend and maintain 4,000, contact departure.", "Delta descend and maintain 4,000."):
            with self.subTest(text=text):
                result = explain(text, "controller", SPEECH, "faa")
                self.assertNotEqual(result["status"], "explained")
                self.assertIsNone(result["explanation"])

    def test_spoken_airline_names_are_not_accepted_for_recorded_icao_clips(self):
        self.assertNotEqual(explain("Delta 412 descend to 4,000 feet.", "controller", SPEECH)["status"], "explained")
        self.assertEqual(explain("DAL 412 descend to 4000.", "controller", SPEECH)["status"], "uncertain")
