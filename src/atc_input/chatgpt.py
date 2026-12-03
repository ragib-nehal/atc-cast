"""Read a transcript with the listener's own ChatGPT plan, then keep only what the words support.

Uses OpenAI's "Sign in with ChatGPT" open-source path (developers.openai.com/siwc):
the person signs in with their own account and the app spends their plan's
included usage. PKCE with S256, loopback redirect, no client secret. Tokens live
in ~/.config/atc-cast/chatgpt.json with owner-only permissions, never in the repo
or the data root.

Nothing is sent unless the recording's source is approved for external
processing; the caller checks that before calling `interpret`.

The model's reply is a proposal. `validate` drops any part whose quoted words are
not in the transcript, whose numbers are not in those words, or which states a
motive. The deterministic clause reading stays the reference.
"""

import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import uuid
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .understand import tokenize

AUTHORIZE = "https://auth.openai.com/api/accounts/authorize"
TOKEN = "https://auth.openai.com/api/accounts/oauth/token"
REVOKE = "https://auth.openai.com/api/accounts/oauth/revoke"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
APP_NAME = "ATC Cast"
MANAGE_USAGE = "https://chatgpt.com/settings/usage"
STORE = Path.home() / ".config" / "atc-cast" / "chatgpt.json"
MOTIVE = re.compile(r"\b(because|probably|likely|wants? to|intends?|in order to|so that|seems|maybe|perhaps|tired|angry|joking|joke)\b",
                    re.IGNORECASE)
KINDS = {"instruction", "report", "question", "readback", "problem", "social", "other"}

INSTRUCTIONS = """You explain one recorded air traffic control radio transmission to an aviation enthusiast.
Return only JSON: {"parts": [{"words": "...", "kind": "...", "meaning": "..."}],
 "possible_mishearings": [{"heard": "...", "could_be": "...", "evidence": "..."}]}.
Rules:
- Cover the transmission in order. Each part's "words" must be copied exactly from the transcript.
- "kind" is one of: instruction, report, question, readback, problem, social, other.
- "meaning" is one plain sentence about what those words say. Keep every callsign, number, unit, and direction exactly as spoken.
- Never give a reason, motive, mood, or intent. Never add facts that are not in the words.
- Talk that is not standard phraseology (chat, jokes, small talk): kind "other", and say only what the words literally say.
- If words are unclear or garbled, kind "other" and meaning "Not clear from the transcript."
- A possible emergency or problem: kind "problem", meaning quotes the words.
- "possible_mishearings" (at most 5): words the speech recognizer probably got wrong. "heard" is copied
  exactly from the transcript; "could_be" is the likely spoken phrase (a real airline radio name, a
  phonetic letter, a facility, standard phraseology) and keeps every number from "heard" unchanged;
  "evidence" names what in the transcript or in "nearby_callsigns" supports it. Leave it empty if unsure.
"""


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _jwt_claims(token: str) -> dict:
    try:
        payload = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError):
        return {}


class ChatGPTPlan:
    def __init__(self, store: Path = STORE, opener: Callable = urlopen, clock: Callable[[], float] = time.time):
        self.store = store
        self.opener = opener
        self.clock = clock
        self.lock = threading.Lock()
        self.pending: dict[str, dict] = {}
        self.state = self._load()

    # ---- storage ----
    def _load(self) -> dict:
        try:
            return json.loads(self.store.read_text())
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        self.store.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = self.store.with_suffix(".tmp")
        temp.write_text(json.dumps(self.state, indent=2))
        os.chmod(temp, 0o600)
        temp.replace(self.store)

    def status(self) -> dict:
        signed_in = bool(self.state.get("refresh_token"))
        return {"signed_in": signed_in, "email": self.state.get("email") if signed_in else None,
                "model": self.state.get("model"), "manage_usage": MANAGE_USAGE}

    # ---- sign-in ----
    def start(self, redirect_uri: str) -> str:
        """Build the authorization URL. First sign-in registers this app; later ones reuse the issued client ID."""
        host_id = self.state.get("ext_agent_host_id", "")
        if not host_id.startswith(("urn:uuid:", "urn:ietf:params:oauth:jwk-thumbprint:", "did:key:")):
            # OpenAI accepts only prefixed host IDs; a UUIDv4 under urn:uuid: is the supported simple form.
            host_id = self.state["ext_agent_host_id"] = f"urn:uuid:{uuid.uuid4()}"
        verifier = _b64(secrets.token_bytes(48))
        state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        client_id = self.state.get("client_id")
        params = {
            "response_type": "code", "client_id": client_id or "dynamic_agent_client",
            "redirect_uri": redirect_uri, "scope": SCOPES, "resource": RESOURCE, "state": state, "nonce": nonce,
            "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()), "code_challenge_method": "S256",
            "ext_agent_host_id": host_id,
        }
        if client_id:
            if self.state.get("email"):
                params["login_hint"] = self.state["email"]
        else:
            params["agent_name_hint"] = APP_NAME
        with self.lock:
            self.pending = {state: {"verifier": verifier, "redirect_uri": redirect_uri, "at": self.clock()}}
        self._save()
        return f"{AUTHORIZE}?{urlencode(params)}"

    def finish(self, query: dict) -> None:
        """Handle the loopback callback: check state, keep the issued client ID, exchange the code."""
        state = query.get("state")
        with self.lock:
            attempt = self.pending.pop(state, None) if state else None
        if not attempt or self.clock() - attempt["at"] > 600:
            raise ValueError("This sign-in link expired or did not come from this app. Start again.")
        if query.get("error"):
            raise ValueError("Sign-in was cancelled.")
        if query.get("client_id"):
            self.state["client_id"] = query["client_id"]
        if not self.state.get("client_id") or not query.get("code"):
            raise ValueError("ChatGPT did not return a sign-in code. Start again.")
        tokens = self._token({"grant_type": "authorization_code", "client_id": self.state["client_id"],
                              "code": query["code"], "code_verifier": attempt["verifier"],
                              "redirect_uri": attempt["redirect_uri"], "resource": RESOURCE})
        self._keep(tokens)

    def _token(self, body: dict) -> dict:
        request = Request(TOKEN, data=urlencode(body).encode(), method="POST",
                          headers={"Content-Type": "application/x-www-form-urlencoded"})
        with self.opener(request, timeout=20) as response:
            return json.load(response)

    def _keep(self, tokens: dict) -> None:
        self.state.update({
            "access_token": tokens["access_token"], "refresh_token": tokens.get("refresh_token", self.state.get("refresh_token")),
            "expires_at": self.clock() + float(tokens.get("expires_in", 3600)) - 60,
        })
        if tokens.get("id_token"):
            self.state["email"] = _jwt_claims(tokens["id_token"]).get("email", self.state.get("email"))
        self._save()

    def access_token(self) -> str:
        with self.lock:  # The refresh token rotates, so refreshes must not overlap.
            if not self.state.get("refresh_token"):
                raise PermissionError("Sign in with ChatGPT first.")
            if self.clock() < self.state.get("expires_at", 0):
                return self.state["access_token"]
            try:
                tokens = self._token({"grant_type": "refresh_token", "client_id": self.state["client_id"],
                                      "refresh_token": self.state["refresh_token"], "resource": RESOURCE})
            except HTTPError as error:
                if error.code in (400, 401):  # invalid_grant: the session ended; sign in again.
                    self.sign_out(revoke=False)
                    raise PermissionError("Your ChatGPT session ended. Sign in again.") from error
                raise
            self._keep(tokens)
            return self.state["access_token"]

    def sign_out(self, revoke: bool = True) -> None:
        if revoke and self.state.get("refresh_token") and self.state.get("client_id"):
            body = urlencode({"token": self.state["refresh_token"], "token_type_hint": "refresh_token",
                              "client_id": self.state["client_id"]}).encode()
            try:
                self.opener(Request(REVOKE, data=body, method="POST"), timeout=10).close()
            except (HTTPError, URLError, OSError):
                pass
        for key in ("access_token", "refresh_token", "expires_at", "email"):
            self.state.pop(key, None)
        self._save()

    # ---- inference ----
    def models(self) -> list[dict]:
        request = Request(f"{RESOURCE}/models", headers={"Authorization": f"Bearer {self.access_token()}"})
        with self.opener(request, timeout=20) as response:
            payload = json.load(response)
        rows = payload.get("models") or payload.get("data") or []
        return [{"slug": row.get("slug") or row.get("id"), "name": row.get("display_name") or row.get("slug") or row.get("id")}
                for row in rows if row.get("visibility", "list") == "list"]

    def choose_model(self, slug: str) -> None:
        self.state["model"] = slug
        self._save()

    def interpret(self, transcript: str, understanding: dict, role: str, nearby: list[str] | None = None) -> dict:
        """Stream one reading from the user's plan; return the raw text and the validated parts."""
        model = self.state.get("model") or (self.models() or [{}])[0].get("slug")
        if not model:
            raise ValueError("No ChatGPT model is available on this account.")
        prompt = json.dumps({
            "speaker_role_from_dataset": role, "transcript": transcript,
            "rule_based_parts": [{"words": c["words"], "meaning": c["line"]} for c in understanding.get("clauses", [])],
            "rule_based_unmatched": [u["words"] for u in understanding.get("unmatched", [])],
            "nearby_callsigns": nearby or [],
        }, ensure_ascii=False)
        body = {"model": model, "instructions": INSTRUCTIONS, "store": False, "stream": True,
                "input": [{"role": "user", "content": [{"type": "input_text", "text": prompt}]}]}
        request = Request(f"{RESOURCE}/responses", data=json.dumps(body).encode(), method="POST",
                          headers={"Authorization": f"Bearer {self.access_token()}", "Content-Type": "application/json",
                                   "Accept": "text/event-stream"})
        started = time.perf_counter()
        text, completed = [], False
        try:
            with self.opener(request, timeout=60) as response:
                event = None
                for raw in response:
                    line = raw.decode("utf-8", "replace").rstrip("\n")
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        data = json.loads(line[5:].strip() or "{}")
                        kind = data.get("type", event)
                        if kind == "response.output_text.delta":
                            text.append(data.get("delta", ""))
                        elif kind == "response.completed":
                            completed = True
                        elif kind in {"response.failed", "response.incomplete", "error"}:
                            raise RuntimeError(_plan_error(data))
        except HTTPError as error:
            raise RuntimeError(_plan_error(_json_body(error))) from error
        if not completed:
            raise RuntimeError("ChatGPT stopped before finishing. Try again.")
        raw_text = "".join(text)
        return {"model": model, "seconds": round(time.perf_counter() - started, 2), "raw": raw_text,
                **validate(raw_text, transcript, nearby)}


def _json_body(error: HTTPError) -> dict:
    try:
        return json.loads(error.read() or b"{}")
    except ValueError:
        return {}


def _plan_error(payload: dict) -> str:
    error = payload.get("error") or payload.get("response", {}).get("error") or {}
    code = error.get("code") if isinstance(error, dict) else None
    return {
        "subscription_sharing_usage_limit_exceeded": "Your ChatGPT plan's limit for this app is reached. Manage usage to continue.",
        "subscription_sharing_user_not_eligible": "This ChatGPT account's plan can't be used in other apps.",
        "subscription_sharing_usage_unavailable": "ChatGPT plan usage is unavailable right now. Try again soon.",
        "subscription_sharing_invalid_user": "Your ChatGPT session isn't valid. Sign in again.",
    }.get(code, "ChatGPT could not read this transmission. Try again.")


def _numbers(text: str) -> set[str]:
    return {u.text.replace(".", "") for u in tokenize(text) if u.number}


def validate(raw_text: str, transcript: str, nearby: list[str] | None = None) -> dict:
    """Keep only parts whose words are in the transcript, whose numbers come from those words, and that state no motive."""
    try:
        start, end = raw_text.index("{"), raw_text.rindex("}") + 1
        proposal = json.loads(raw_text[start:end])
    except ValueError:
        return {"parts": [], "mishearings": [], "dropped": [{"reason": "The reply was not in the expected format."}]}
    parts, dropped = [], []
    lower = transcript.lower()
    cursor = 0
    for part in proposal.get("parts", []) if isinstance(proposal, dict) else []:
        words = str(part.get("words", "")).strip()
        meaning = str(part.get("meaning", "")).strip()
        kind = part.get("kind") if part.get("kind") in KINDS else "other"
        where = lower.find(words.lower(), cursor) if words else -1
        if where < 0:
            where = lower.find(words.lower()) if words else -1
        reason = None
        if not words or not meaning or where < 0:
            reason = "Its quoted words are not in the transcript."
        elif not _numbers(meaning) <= _numbers(words):
            reason = "It contains a number that is not in its words."
        elif MOTIVE.search(meaning):
            reason = "It states a reason, mood, or intent the words don't say."
        if reason:
            dropped.append({"words": words, "meaning": meaning, "reason": reason})
            continue
        cursor = where + len(words)
        parts.append({"words": transcript[where:where + len(words)], "span": [where, where + len(words)],
                      "kind": kind, "meaning": meaning})
    mishearings = []
    allowed = {n for c in (nearby or []) for n in re.findall(r"\d+", c)}
    for item in (proposal.get("possible_mishearings") or [])[:5] if isinstance(proposal, dict) else []:
        if not isinstance(item, dict):
            continue
        heard, could_be = str(item.get("heard", "")).strip(), str(item.get("could_be", "")).strip()
        evidence = str(item.get("evidence", "")).strip()
        where = lower.find(heard.lower()) if heard else -1
        if where < 0 or not could_be or could_be.lower() == heard.lower():
            continue  # Must point at words that are really in the transcript.
        if not _numbers(could_be) <= (_numbers(heard) | allowed) or MOTIVE.search(evidence):
            continue  # No new numbers, no stated reasons.
        mishearings.append({"heard": transcript[where:where + len(heard)], "span": [where, where + len(heard)],
                            "could_be": could_be, "evidence": evidence})
    return {"parts": parts, "mishearings": mishearings, "dropped": dropped}
