"""ChatGPT plan reading: sign-in flow, token handling, validation, and the permission gate. No network."""

import base64
import hashlib
import io
import json
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from atc_input.chatgpt import ChatGPTPlan, validate


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def id_token(email):
    payload = base64.urlsafe_b64encode(json.dumps({"email": email}).encode()).rstrip(b"=").decode()
    return f"h.{payload}.s"


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.now = 1000.0
        self.requests = []
        self.replies = []
        self.plan = ChatGPTPlan(Path(self.temp.name) / "chatgpt.json", self.opener, lambda: self.now)

    def tearDown(self):
        self.temp.cleanup()

    def opener(self, request, timeout):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return Reply(reply if isinstance(reply, bytes) else json.dumps(reply).encode())

    def sign_in(self):
        url = self.plan.start("http://127.0.0.1:8770/auth/callback")
        params = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        self.replies.append({"access_token": "a1", "refresh_token": "r1", "expires_in": 3600,
                             "id_token": id_token("pilot@example.com")})
        self.plan.finish({"state": params["state"], "code": "c1", "client_id": "oaiapp_123"})
        return params

    def test_first_sign_in_registers_with_pkce_and_later_ones_reuse_the_issued_client(self):
        first = self.sign_in()
        self.assertEqual(first["client_id"], "dynamic_agent_client")
        self.assertEqual(first["agent_name_hint"], "ATC Cast")
        self.assertEqual(first["code_challenge_method"], "S256")
        self.assertRegex(first["ext_agent_host_id"], r"^urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
        self.assertIn("chatgpt.tokens.use.direct", first["scope"])
        exchange = parse_qs(self.requests[0].data.decode())
        self.assertEqual(exchange["client_id"], ["oaiapp_123"])
        verifier = exchange["code_verifier"][0]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(challenge, first["code_challenge"])
        self.assertEqual(self.plan.status()["email"], "pilot@example.com")
        self.assertEqual(self.plan.store.stat().st_mode & 0o777, 0o600)
        again = {k: v[0] for k, v in parse_qs(urlsplit(self.plan.start("http://127.0.0.1:8770/auth/callback")).query).items()}
        self.assertEqual(again["client_id"], "oaiapp_123")
        self.assertNotIn("agent_name_hint", again)
        self.assertEqual(again["ext_agent_host_id"], first["ext_agent_host_id"])

    def test_a_callback_with_an_unknown_state_is_refused(self):
        self.plan.start("http://127.0.0.1:8770/auth/callback")
        with self.assertRaises(ValueError):
            self.plan.finish({"state": "forged", "code": "c1", "client_id": "oaiapp_123"})
        self.assertEqual(self.requests, [])

    def test_expired_access_tokens_refresh_and_a_dead_session_signs_out(self):
        self.sign_in()
        self.now += 4000
        self.replies.append({"access_token": "a2", "refresh_token": "r2", "expires_in": 3600})
        self.assertEqual(self.plan.access_token(), "a2")
        self.assertEqual(parse_qs(self.requests[-1].data.decode())["refresh_token"], ["r1"])
        self.now += 4000
        self.replies.append(HTTPError("u", 400, "invalid_grant", Message(), io.BytesIO(b"{}")))
        with self.assertRaises(PermissionError):
            self.plan.access_token()
        self.assertFalse(self.plan.status()["signed_in"])

    def test_a_reading_counts_only_after_the_stream_completes(self):
        self.sign_in()
        self.plan.choose_model("fast-model")
        reply = json.dumps({"parts": [{"words": "csa eight two seven", "kind": "other", "meaning": "Aircraft CSA 827."},
                                      {"words": "descend to flight level one two zero", "kind": "instruction",
                                       "meaning": "Descend to flight level 120."}]})
        stream = (f"event: response.output_text.delta\ndata: {json.dumps({'type': 'response.output_text.delta', 'delta': reply})}\n\n"
                  "event: response.completed\ndata: {\"type\": \"response.completed\"}\n\n").encode()
        self.replies.append(stream)
        reading = self.plan.interpret("csa eight two seven descend to flight level one two zero", {}, "controller")
        self.assertEqual([p["meaning"] for p in reading["parts"]], ["Aircraft CSA 827.", "Descend to flight level 120."])
        body = json.loads(self.requests[-1].data)
        self.assertEqual((body["store"], body["stream"], body["model"]), (False, True, "fast-model"))
        self.replies.append(f"data: {json.dumps({'type': 'response.output_text.delta', 'delta': reply})}\n\n".encode())
        with self.assertRaises(RuntimeError):
            self.plan.interpret("csa eight two seven descend to flight level one two zero", {}, "controller")


class ValidateTests(unittest.TestCase):
    transcript = "csa two nine six praha radar contact climb flight level three three zero the weather is lovely"

    def check(self, parts):
        return validate(json.dumps({"parts": parts}), self.transcript)

    def test_parts_keep_their_spans_when_the_words_and_numbers_match(self):
        result = self.check([{"words": "climb flight level three three zero", "kind": "instruction",
                              "meaning": "Climb to flight level 330."}])
        part = result["parts"][0]
        self.assertEqual(self.transcript[slice(*part["span"])], "climb flight level three three zero")

    def test_invented_words_numbers_and_motives_are_dropped(self):
        result = self.check([
            {"words": "descend flight level two four zero", "kind": "instruction", "meaning": "Descend to 240."},
            {"words": "climb flight level three three zero", "kind": "instruction", "meaning": "Climb to flight level 350."},
            {"words": "the weather is lovely", "kind": "other", "meaning": "The controller is joking because traffic is light."},
        ])
        self.assertEqual(result["parts"], [])
        self.assertEqual(len(result["dropped"]), 3)

    def test_possible_mishearings_point_at_real_words_and_add_no_numbers(self):
        reply = json.dumps({"parts": [], "possible_mishearings": [
            {"heard": "csa two nine six", "could_be": "CSA 296", "evidence": "Airline name."},
            {"heard": "praha radar", "could_be": "Prague Radar", "evidence": "Facility name."},
            {"heard": "csa two nine six", "could_be": "CSA 297", "evidence": "Nearby traffic."},
            {"heard": "lufthansa four", "could_be": "Lufthansa 4", "evidence": "Not in the transcript."},
            {"heard": "the weather", "could_be": "the wind", "evidence": "Probably meant wind."},
        ]})
        result = validate(reply, self.transcript)
        self.assertEqual([m["could_be"] for m in result["mishearings"]], ["CSA 296", "Prague Radar"])
        self.assertEqual(validate(reply, self.transcript, ["CSA297"])["mishearings"][2]["could_be"], "CSA 297")

    def test_a_reply_that_is_not_json_yields_nothing(self):
        self.assertEqual(validate("Sure! Here's what it means...", self.transcript)["parts"], [])


if __name__ == "__main__":
    unittest.main()
