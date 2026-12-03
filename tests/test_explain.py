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

    def test_spoken_form_from_the_tuned_model_keeps_raw_evidence_and_writes_the_callsign(self):
        text = "csa eight two seven descend to flight level one two zero"
        result = explain(text, "controller", SPEECH)
        self.assertEqual(result["status"], "explained")
        self.assertEqual(result["explanation"], "The controller tells CSA 827 to descend to flight level 120.")
        callsign = result["callsign"]
        self.assertEqual((callsign["raw"], callsign["written"], callsign["designator"]),
                         ("csa eight two seven", "CSA 827", "CSA827"))
        self.assertEqual(text[slice(*callsign["span"])], "csa eight two seven")
        command = result["commands"][0]
        self.assertEqual(text[slice(*command["value_span"])], "one two zero")
        heading = explain("csa five six zero turn right heading two six zero", "controller", SPEECH)
        self.assertEqual(heading["explanation"], "The controller tells CSA 560 to turn right to heading 260°.")
        letters = explain("austrian three two five golf praha radar contact climb flight level three zero zero",
                          "controller", SPEECH)
        self.assertEqual(letters["callsign"]["written"], "Austrian 325G")
        self.assertEqual(letters["callsign"]["designator"], "AUA325G")

    def test_radar_contact_is_stated_and_other_extra_wording_still_withholds(self):
        contact = explain("csa two nine six praha radar radar contact climb to flight level three three zero",
                          "controller", SPEECH)
        self.assertEqual(contact["explanation"],
                         "The controller confirms radar contact and tells CSA 296 to climb to flight level 330.")
        for text in ("lufthansa zero nine hotel proceed direct bumil",
                     "sky travel one zero three four climb flight level one six zero contact one two zero two seven five",
                     "csa two nine six climb flight level three three zero speed two five zero",
                     "climb flight level three three zero"):
            with self.subTest(text=text):
                result = explain(text, "controller", SPEECH)
                self.assertNotEqual(result["status"], "explained")
                self.assertIsNone(result["explanation"])

    def test_whisper_repetition_loops_are_not_explained(self):
        looping = [{"avg_logprob": -0.2, "no_speech_prob": 0.01, "compression_ratio": 6.3}]
        result = explain("CSA 827 descend to flight level 120.", "controller", looping)
        self.assertEqual(result["reason_code"], "asr_signal")
