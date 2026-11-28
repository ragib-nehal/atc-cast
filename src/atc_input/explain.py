"""Extract one clearly addressed altitude or heading instruction."""

import math
import re

DIGITS = {word: str(index) for index, word in enumerate(
    ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
)}
DIGITS["niner"] = "9"
DIGIT = "(?:" + "|".join(DIGITS) + ")"
NUMBER = rf"(?:[0-9]{{1,2}},[0-9]{{3}}|[0-9]{{1,5}}|[0-9](?:[ -][0-9]){{1,4}}|{DIGIT}(?:[ -]{DIGIT}){{0,4}})"
CALLSIGN = r"(?-i:[A-Z]{3} *[0-9]{1,4}[A-Z]?)"
# Reviewed radiotelephony designators for carriers common in the New York area
# (FAA JO 7340.2, Chapter 3). Spoken "Delta 412" is the aircraft DAL412.
TELEPHONY = {
    "Delta": "DAL", "American": "AAL", "United": "UAL", "JetBlue": "JBU", "Southwest": "SWA",
    "Spirit Wings": "NKS", "Frontier Flight": "FFT", "Alaska": "ASA", "Brickyard": "RPA",
    "Endeavor": "EDV", "Envoy": "ENY", "SkyWest": "SKW", "Piedmont": "PDT",
    "Air Canada": "ACA", "Speedbird": "BAW", "Virgin": "VIR", "Lufthansa": "DLH", "Airfrans": "AFR",
    "KLM": "KLM", "Shamrock": "EIN", "Iberia": "IBE", "Swiss": "SWR", "Emirates": "UAE",
    "Qatari": "QTR", "Turkish": "THY", "Elal": "ELY", "FedEx": "FDX", "UPS": "UPS",
    "Giant": "GTI", "Jazz": "JZA", "Lindbergh": "GJS", "Moxy": "MXY",
}
SPOKEN = "|".join(re.escape(name).replace(r"\ ", " +") for name in sorted(TELEPHONY, key=len, reverse=True))
SPOKEN_CALLSIGN = rf"(?i:{SPOKEN}) +(?-i:[0-9]{{1,4}}[A-Z]{{0,2}})"
END = r"[.!]?[ \t]*"


def _patterns(phraseology: str) -> tuple[re.Pattern, re.Pattern]:
    """ICAO: designator callsigns and explicit units. FAA adds spoken airline names and bare altitudes."""
    callsign = CALLSIGN if phraseology == "icao" else f"(?:{CALLSIGN}|{SPOKEN_CALLSIGN})"
    address = rf"[ \t]*(?P<callsign>{callsign})(?:,[ \t]*|[ \t]+)"
    feet = rf"(?P<feet>{NUMBER}) +(?P<feet_unit>feet)" if phraseology == "icao" else rf"(?P<feet>{NUMBER})(?: +(?P<feet_unit>feet))?"
    altitude = re.compile(
        address + rf"(?P<command>(?P<action>climb|descend|maintain)"
        rf"(?:(?P<maintain> +and +maintain)| +to)? +"
        rf"(?:(?:flight +level +|fl *)(?P<level>{NUMBER})|{feet}))" + END,
        re.IGNORECASE,
    )
    heading = re.compile(
        address + rf"(?P<command>(?:turn +(?P<direction>left|right)(?: +to)?|fly)"
        rf" +heading +(?P<value>{NUMBER})(?: +degrees)?)" + END,
        re.IGNORECASE,
    )
    return altitude, heading


PATTERNS = {name: _patterns(name) for name in ("icao", "faa")}
ALTITUDE, HEADING = PATTERNS["icao"]


def designator(callsign: str) -> str:
    """The ICAO form used by ADS-B: spoken airline names map through TELEPHONY; spacing is removed."""
    words = callsign.split()
    for size in (2, 1):
        name = " ".join(words[:size])
        for spoken, code in TELEPHONY.items():
            if spoken.lower() == name.lower() and len(words) > size:
                return code + "".join(words[size:]).upper()
    return "".join(words).upper()
COMMAND_WORD = re.compile(r"\b(climb|descend|maintain|heading|turn)\b", re.IGNORECASE)
EXTRA_CLAUSE = re.compile(r"\b(contact|cleared|correction|negative|disregard|expect|until|after|proceed|"
                          r"runway|cross|traffic|qnh|knots|report|if|at least)\b", re.IGNORECASE)
GLOSSARY = {
    "flight_level": {
        "term": "Flight level",
        "definition": "A pressure-based level referenced to the standard altimeter setting.",
        "source": "https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/glossary-f.html",
    },
    "degrees": {
        "term": "Heading",
        "definition": "The direction the aircraft is pointed, expressed in degrees.",
        "source": "https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/glossary-h.html",
    },
}


def _number(raw: str) -> int:
    return int("".join(DIGITS.get(token, token)
                       for token in re.split("[ -]+", raw.replace(",", "").lower())))


def _withhold(status: str, code: str, reason: str) -> dict:
    return {"status": status, "reason_code": code, "reason": reason, "callsign": None,
            "commands": [], "explanation": None, "glossary": []}


def _speech_is_clear(segments: list[dict]) -> bool:
    # Development screening signals, not calibrated probabilities of correctness.
    return bool(segments) and all(
        all(type(s.get(field)) in (int, float) and math.isfinite(s[field])
            for field in ("avg_logprob", "no_speech_prob"))
        and s["avg_logprob"] >= -1.0 and s["no_speech_prob"] <= 0.6
        for s in segments
    )


def explain(text: str, speaker_role: str, segments: list[dict], phraseology: str = "icao") -> dict:
    """Explain one supported instruction. `phraseology` is "icao" (recordings) or "faa" (US live feeds)."""
    altitude_pattern, heading_pattern = PATTERNS[phraseology]
    if speaker_role in {"pilot", "other"}:
        return _withhold("unsupported", "not_controller", "This clip is not a controller instruction.")
    if speaker_role != "controller":
        return _withhold("uncertain", "speaker_unclear", "The controller's role could not be verified.")
    if not text.strip():
        return _withhold("uncertain", "empty_transcript", "Speech recognition returned no text.")
    if not _speech_is_clear(segments):
        return _withhold("uncertain", "asr_signal", "The speech recognizer did not produce a clear transcript.")
    if EXTRA_CLAUSE.search(text):
        return _withhold("unsupported", "additional_content",
                         "This transmission includes wording outside the demo's supported instructions.")

    if match := altitude_pattern.fullmatch(text):
        kind, direction = "altitude", None
        action, maintain = match["action"].lower(), bool(match["maintain"])
        unit, value_group = ("flight_level", "level") if match["level"] is not None else ("feet", "feet")
        value = _number(match[value_group])
        if (action == "maintain" and maintain) or not 0 < value <= (999 if unit == "flight_level" else 60000):
            return _withhold("uncertain", "invalid_altitude", "The altitude instruction could not be verified.")
        if unit == "feet" and not match["feet_unit"] and (value < 1000 or value % 100):
            # A bare number is read as feet only when it has the form of a US altitude.
            return _withhold("uncertain", "invalid_altitude", "The altitude instruction could not be verified.")
        target = f"flight level {value:02d}" if unit == "flight_level" else f"{value:,} feet"
        phrase = f"maintain {target}" if action == "maintain" else f"{action} to {target}"
        if maintain:
            phrase += " and stay there"
    elif match := heading_pattern.fullmatch(text):
        kind, unit, value_group = "heading", "degrees", "value"
        direction = match["direction"].lower() if match["direction"] else None
        action, maintain = "turn" if direction else "fly", False
        value = _number(match[value_group])
        if not 1 <= value <= 360:
            return _withhold("uncertain", "invalid_heading", "The heading is outside the supported range.")
        target = f"heading {value:03d}°"
        phrase = f"turn {direction} to {target}" if direction else f"fly {target}"
    elif COMMAND_WORD.search(text):
        return _withhold("uncertain", "incomplete_instruction",
                         "The callsign, exact value, or full wording could not be verified.")
    else:
        return _withhold("unsupported", "no_supported_command", "No supported altitude or heading instruction was found.")

    callsign = match["callsign"]
    return {
        "status": "explained", "reason_code": None, "reason": None,
        "callsign": {"raw": callsign, "span": list(match.span("callsign")), "designator": designator(callsign)},
        "commands": [{
            "kind": kind, "action": action, "value": value, "unit": unit, "direction": direction,
            "maintain_after": maintain, "value_raw": match[value_group],
            "value_span": list(match.span(value_group)), "span": list(match.span("command")),
        }],
        "explanation": f"The controller tells {callsign} to {phrase}.",
        "glossary": [GLOSSARY[unit]] if unit in GLOSSARY else [],
    }
