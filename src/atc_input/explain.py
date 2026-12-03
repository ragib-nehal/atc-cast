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
    "Scandinavian": "SAS", "Dynasty": "CAL", "Saudia": "SVA", "Air India": "AIC", "Japan Air": "JAL",
    "Korean Air": "KAL", "Cathay": "CPA", "Aeromexico": "AMX", "Avianca": "AVA", "Copa": "CMP",
    "Etihad": "ETD", "Air China": "CCA", "Asiana": "AAR", "Kalitta": "CKS", "Atlas": "GTI",
    "Aer Lingus": "EIN", "Ethiopian": "ETH", "Egyptair": "MSR", "Royal Air Maroc": "RAM", "Kuwaiti": "KAC",
    "Pakistan": "PIA", "Polish": "LOT", "Alitalia": "ITY", "Itarrow": "ITY", "Finnair": "FIN", "Icelandair": "ICE",
    "Caribbean": "BWA", "Westjet": "WJA", "Sun Country": "SCX", "Breeze": "MXY", "Hawaiian": "HAL",
    "Singapore": "SIA", "All Nippon": "ANA", "Eva": "EVA", "China Southern": "CSN", "China Eastern": "CES",
    "Aerolineas": "ARG", "LATAM": "LAN", "Kenya": "KQA", "South African": "SAA", "Royal Jordanian": "RJA",
    "Edelweiss": "EDW", "Condor": "CFG", "Brussels": "BEL", "Air Europa": "AEA", "Air Portugal": "TAP",
    "Norse": "NBT", "Uzbek": "UZB", "Air Serbia": "ASL", "Volaris": "VOI", "Sky Chile": "SKU", "Cayman": "CAY",
    "Bahamas": "BHS", "Flair": "FLE", "Porter": "POE", "Atlantic Sun": "ASN",
    "Giant": "GTI", "Jazz": "JZA", "Lindbergh": "GJS", "Moxy": "MXY",
    # Carriers common in the UWB-ATCC (Czech airspace) recordings.
    "Austrian": "AUA", "Sky Travel": "TVS", "Easy": "EZY", "Speed Bird": "BAW",
}
SPOKEN = "|".join(re.escape(name).replace(r"\ ", " +") for name in sorted(TELEPHONY, key=len, reverse=True))
SPOKEN_CALLSIGN = (rf"(?i:{SPOKEN}) +(?:(?-i:[0-9]{{1,4}}[A-Z]{{0,2}})(?: (?i:heavy|super))?"
                   rf"|(?i:{'|'.join(DIGITS)})(?: (?i:{'|'.join(DIGITS)})){{0,3}}(?: (?i:heavy|super))?)")
END = r"[.!]?[ \t]*"
PHONETIC = ("alpha alfa bravo charlie delta echo foxtrot golf hotel india juliet juliett kilo lima mike "
            "november oscar papa quebec romeo sierra tango uniform victor whiskey xray yankee zulu").split()
# Words that start an instruction or a number can never be part of an airline name.
NOT_NAME = "|".join([*DIGITS, *PHONETIC, "climb", "descend", "maintain", "turn", "fly", "heading",
                     "flight", "level", "radar", "contact", "hello", "good",
                     # Everyday and ATC words seen before numbers in live traffic ("hold for two two").
                     "hold", "for", "cross", "cleared", "clear", "taxi", "via", "runway", "line", "up", "wait",
                     "the", "we", "got", "you", "your", "on", "at", "to", "and", "then", "with", "is", "are",
                     "monitor", "ground", "tower", "approach", "departure", "squawk", "speed", "expect", "report",
                     "number", "traffic", "ready", "short", "left", "right", "center", "confirm", "roger", "say",
                     # Spoken number words ("one eighty five") are never airline names.
                     "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
                     "nineteen", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
                     "hundred", "thousand", "point", "decimal", "them", "it", "will", "be", "open"])
# The fine-tuned recognizer writes the corpus's spoken form: "csa eight two seven".
SPOKEN_FORM = (rf"(?-i:(?!(?:{NOT_NAME})\b)[a-z]+(?: (?!(?:{NOT_NAME})\b)[a-z]+)?"
               rf" (?:{DIGIT})(?: (?:{DIGIT})){{0,3}}(?: (?:{'|'.join(PHONETIC)})){{0,2}})")
# Non-instructional openings allowed between the callsign and the instruction.
# "Radar contact" is stated in the explanation; greetings and the facility name carry no instruction.
OPENING = (r"(?:(?:praha|prague) +radar +contact|(?:praha|prague) +(?:radar|approach|tower|ground|information)|hello|ahoj|"
           r"good +(?:day|morning|afternoon|evening)|radar +contact)")


def _patterns(phraseology: str) -> tuple[re.Pattern, re.Pattern]:
    """ICAO: designator callsigns and explicit units. FAA adds spoken airline names and bare altitudes."""
    callsign = (f"(?:{CALLSIGN}|{SPOKEN_FORM})" if phraseology == "icao"
                else f"(?:{CALLSIGN}|{SPOKEN_CALLSIGN}|{SPOKEN_FORM})")
    address = (rf"[ \t]*(?P<callsign>{callsign})(?:,[ \t]*|[ \t]+)"
               rf"(?P<opening>(?:{OPENING}(?:,[ \t]*|[ \t]+))*)")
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


def spoken_callsign(designator: str) -> str | None:
    """ADS-B "DAL405" -> spoken "Delta 405"; None when the airline's radio name isn't known."""
    match = re.fullmatch(r"([A-Z]{3})(\d{1,4}[A-Z]{0,2})", (designator or "").strip())
    if not match:
        return None
    name = next((spoken for spoken, code in TELEPHONY.items() if code == match[1]), None)
    return f"{name} {match[2]}" if name else None


def _parts(callsign: str) -> tuple[str, str]:
    """Split a callsign into its airline name and its flight number, writing spoken digits and letters."""
    words = callsign.split()
    name, number = [], ""
    for word in words:
        lower = word.lower()
        if lower in {"heavy", "super"} and number:
            continue  # Wake category, spoken after the callsign but not part of it.
        if word[0].isdigit():
            number += word.upper()
        elif lower in DIGITS and (number or name):
            number += DIGITS[lower]
        elif lower in PHONETIC and number:
            number += lower[0].upper()
        elif not number:
            name.append(word)
        else:
            number += word.upper()
    return " ".join(name), number


def written(callsign: str) -> str:
    """Display form: "csa eight two seven" -> "CSA 827", "lufthansa zero nine hotel" -> "Lufthansa 09H"."""
    if not callsign.islower():
        return callsign  # Already written by the recognizer; keep it exactly.
    name, number = _parts(callsign)
    known = next((spoken for spoken in TELEPHONY if spoken.lower() == name), None)
    shown = known or (name.upper() if len(name) == 3 else name.title())
    return f"{shown} {number}"


def designator(callsign: str) -> str:
    """The ICAO form used by ADS-B: spoken airline names map through TELEPHONY; spacing is removed."""
    name, number = _parts(callsign)
    for spoken, code in TELEPHONY.items():
        if spoken.lower() == name.lower() and number:
            return code + number
    if not number:
        return "".join(callsign.split()).upper()
    return (name.upper() if len(name.replace(" ", "")) == 3 else name.replace(" ", "").upper()) + number
COMMAND_WORD = re.compile(r"\b(climb|descend|maintain|heading|turn)\b", re.IGNORECASE)
EXTRA_CLAUSE = re.compile(r"\b((?<!radar )contact|cleared|correction|negative|disregard|expect|until|after|proceed|"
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
        # Whisper's repetition loops ("eight eight eight ...") compress far better than speech.
        and not (type(s.get("compression_ratio")) in (int, float) and s["compression_ratio"] > 2.4)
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
    shown = written(callsign)
    opening = "confirms radar contact and tells" if re.search(r"radar +contact", match["opening"] or "", re.I) else "tells"
    return {
        "status": "explained", "reason_code": None, "reason": None,
        "callsign": {"raw": callsign, "span": list(match.span("callsign")), "written": shown,
                     "designator": designator(callsign)},
        "commands": [{
            "kind": kind, "action": action, "value": value, "unit": unit, "direction": direction,
            "maintain_after": maintain, "value_raw": match[value_group],
            "value_span": list(match.span(value_group)), "span": list(match.span("command")),
        }],
        "explanation": f"The controller {opening} {shown} to {phrase}.",
        "glossary": [GLOSSARY[unit]] if unit in GLOSSARY else [],
    }
