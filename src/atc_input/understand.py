"""Clause-by-clause understanding of one ATC transmission.

Every clause keeps the character span of the words it came from, and every
plain-English line is built from those words alone. Words that match no clause
are returned as `unmatched`, never dropped. Problems (mayday, emergency squawks,
go-around, "unable", ...) are flagged with their exact wording; the module never
guesses severity, cause, or intent.

This layer is deterministic and rule-based. It reads written forms ("CSA 827
descend to FL120") and the fine-tuned recognizer's spoken forms ("csa eight two
seven descend to flight level one two zero").
"""

import re
from dataclasses import dataclass

from .explain import CALLSIGN, DIGITS, PHONETIC, SPOKEN_CALLSIGN, SPOKEN_FORM, TELEPHONY, designator, written

KNOWN_DESIGNATORS = set(TELEPHONY.values())

TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?|\d+(?:[.,]\d+)*")
FACILITY_TYPES = {"radar", "control", "approach", "tower", "ground", "information", "director", "delivery",
                  "departure", "center", "centre", "apron", "radio", "arrival"}
STATIONS = {"praha", "prague", "ruzyne", "bratislava", "wien", "vienna", "rhein", "munich", "muenchen", "warsaw",
            "warszawa", "budapest", "zagreb", "brno", "ostrava", "karlovy", "langen", "maastricht"}
RUNWAY_SIDES = {"left": "L", "right": "R", "center": "C", "centre": "C", "l": "L", "r": "R", "c": "C"}
GREETINGS = [("good", "morning"), ("good", "afternoon"), ("good", "evening"), ("good", "day"), ("good", "night"),
             ("hello",), ("hi",), ("ahoj",), ("dobry", "den"), ("servus",), ("gruss", "gott")]
FAREWELLS = [("good", "bye"), ("good", "by"), ("goodbye",), ("bye",), ("bye", "bye"), ("ciao",), ("nashledanou",),
             ("have", "a", "nice", "day"), ("have", "a", "good", "day"), ("see", "you")]
THANKS = [("thank", "you"), ("thanks",), ("thank", "you", "very", "much"), ("danke",), ("dekuji",), ("diky",)]
ACKS = {("roger",): "Acknowledges", ("wilco",): "Acknowledges and will comply", ("affirm",): "Confirms",
        ("affirmative",): "Confirms", ("copied",): "Acknowledges", ("copy",): "Acknowledges",
        ("correct",): "Confirms it is correct", ("approved",): "Approves"}
PROBLEMS = [("mayday", "mayday", "mayday"), ("pan", "pan", "pan", "pan", "pan", "pan"), ("mayday",), ("pan", "pan"), ("emergency",), ("bird", "strike"), ("engine", "failure"), ("engine", "fire"),
            ("fire",), ("smoke",), ("fuel", "emergency"), ("minimum", "fuel"), ("medical",), ("unable",),
            ("go", "around"), ("going", "around"), ("missed", "approach"), ("tcas", "ra"), ("windshear",),
            ("diverting",), ("divert",), ("say", "again"), ("stop", "immediately"), ("hijack",)]
PROBLEM_STARTS = {words[0] for words in PROBLEMS}
EMERGENCY_SQUAWKS = {"7500": "unlawful interference", "7600": "radio failure", "7700": "general emergency"}
KEYWORDS = {"climb", "descend", "maintain", "climbing", "descending", "maintaining", "turn", "fly", "heading",
            "speed", "direct", "contact", "monitor", "squawk", "qnh", "altimeter", "runway", "cleared", "report",
            "expect", "radar", "roger", "wilco", "taxi", "hold", "line", "vacate", "proceed", "when", "after",
            "until", "traffic", "correction", "good", "hello", "bye", "thank", "thanks", "and", "then", "no",
            "request", "confirm", "standby", "continue", "resume", "level", "for", "flight"}


@dataclass
class Unit:
    """One word or one number, with the raw text span it came from."""
    text: str          # lowercase word, or the number as digits ("126.1")
    start: int
    end: int
    number: bool = False
    spoken: bool = False  # built from spoken digit words, so more digits may follow


def tokenize(raw: str) -> list[Unit]:
    """Join spoken digits into numbers ("one two six decimal one" -> 126.1) and keep raw spans."""
    units: list[Unit] = []
    for match in TOKEN.finditer(raw):
        word = match.group().lower().replace(",", "")
        last = units[-1] if units else None
        if word in DIGITS:
            if last and last.number and last.spoken:
                last.text += DIGITS[word]
                last.end = match.end()
            else:
                units.append(Unit(DIGITS[word], match.start(), match.end(), True, True))
        elif re.fullmatch(r"\d+(?:\.\d+)?", word):
            units.append(Unit(word, match.start(), match.end(), True))
        elif word in {"decimal", "point"} and last and last.number and "." not in last.text:
            last.text += "."
            last.end = match.end()
            last.spoken = True
        elif word in {"thousand", "hundred"} and last and last.number and last.text.isdigit():
            last.text = str(int(last.text) * (1000 if word == "thousand" else 100))
            last.end = match.end()
            last.spoken = False
        else:
            units.append(Unit(word, match.start(), match.end()))
    for unit in units:
        unit.text = unit.text.rstrip(".") if unit.number else unit.text
    return units


class Parser:
    def __init__(self, raw: str, phraseology: str):
        self.raw = raw
        self.units = tokenize(raw)
        self.phraseology = phraseology
        self.clauses: list[dict] = []
        self.callsign: dict | None = None

    # ---- helpers ----
    def word(self, i: int, *options: str) -> bool:
        return i < len(self.units) and not self.units[i].number and self.units[i].text in options

    def seq(self, i: int, words: tuple[str, ...]) -> int | None:
        if all(self.word(i + k, w) for k, w in enumerate(words)):
            return i + len(words)
        return None

    def first_seq(self, i: int, options) -> tuple[int, tuple] | None:
        for words in sorted(options, key=len, reverse=True):
            end = self.seq(i, words)
            if end is not None:
                return end, words
        return None

    def num(self, i: int) -> str | None:
        return self.units[i].text if i < len(self.units) and self.units[i].number else None

    def add(self, kind: str, i: int, j: int, line: str, **fields) -> int:
        span = [self.units[i].start, self.units[j - 1].end]
        self.clauses.append({"kind": kind, "span": span, "words": self.raw[span[0]:span[1]], "line": line, **fields})
        return j

    def runway(self, i: int) -> tuple[str, int] | None:
        value = self.num(i)
        if value is None or not value.isdigit() or not 1 <= int(value) <= 36:
            return None
        side = ""
        if i + 1 < len(self.units) and self.units[i + 1].text in RUNWAY_SIDES:
            side, i = RUNWAY_SIDES[self.units[i + 1].text], i + 1
        return f"{int(value):02d}{side}", i + 1

    def name_until(self, i: int, stop_at_number: bool = True, limit: int = 3) -> int:
        j = i
        while j < len(self.units) and j - i < limit and not self.units[j].number and self.units[j].text not in KEYWORDS | PROBLEM_STARTS:
            j += 1
        return j

    # ---- callsign ----
    def registration_at(self, i: int) -> int | None:
        """A callsign spelled in the phonetic alphabet, as light aircraft use: "sierra papa sierra" -> SPS."""
        j = i
        while j < len(self.units) and self.units[j].text in PHONETIC and j - i < 5:
            j += 1
        if j - i < 3 or i != 0 or self.phraseology == "faa":
            # Taxiways ("kilo echo", "juliet zulu hotel") are phonetic too. Registrations must open
            # the call, and US registrations start with "November" and digits, never letters alone.
            return None
        letters = "".join(self.units[k].text[0].upper() for k in range(i, j))
        text = self.raw[self.units[i].start:self.units[j - 1].end]
        self.callsign = {"raw": text, "span": [self.units[i].start, self.units[j - 1].end],
                         "written": letters, "designator": letters}
        return self.add("callsign", i, j, f"Addressed to {letters}", written=letters, designator=letters)

    def callsign_at(self, i: int) -> int | None:
        pattern = (f"(?:{CALLSIGN}|{SPOKEN_FORM})" if self.phraseology == "icao"
                   else f"(?:{CALLSIGN}|{SPOKEN_CALLSIGN}|{SPOKEN_FORM})")
        start = self.units[i].start
        match = re.compile(pattern).match(self.raw, start)
        if not match:
            return None
        end = match.end()
        j = i
        while j < len(self.units) and self.units[j].end <= end:
            j += 1
        if j == i or self.units[j - 1].end != end:
            return None
        text = match.group()
        if self.phraseology == "faa" and re.fullmatch(CALLSIGN, text) and text[:3] not in KNOWN_DESIGNATORS:
            return None  # A written "LST2L" is not a known airline; don't invent an aircraft from it.
        self.callsign = {"raw": text, "span": [start, end], "written": written(text), "designator": designator(text)}
        return self.add("callsign", i, j, f"Addressed to {written(text)}", written=written(text),
                        designator=designator(text))

    # ---- clause families ----
    def altitude(self, i: int) -> int | None:
        j, verb = i, None
        if self.word(j, "cleared") and (self.word(j + 1, "level", "flight", "fl") or
                                        (self.word(j + 1, "to") and self.word(j + 2, "level", "flight", "fl"))):
            verb, j = "cleared", j + (2 if self.word(j + 1, "to") else 1)
        elif self.word(j, "climb", "descend", "maintain", "climbing", "descending", "maintaining", "leaving", "passing",
                     "level", "stop"):
            verb = self.units[j].text
            j += 1
            if verb == "stop":
                if not self.word(j, "climb", "descent"):
                    return None
                verb, j = f"stop {self.units[j].text} at", j + (2 if self.word(j + 1, "at") else 1)
            if self.word(j, "and") and self.word(j + 1, "maintain"):
                verb, j = f"{verb} and maintain", j + 2
            if self.word(j, "to", "at"):
                j += 1
        unit = None
        if self.word(j, "flight") and self.word(j + 1, "level"):
            unit, j = "flight_level", j + 2
        elif self.word(j, "fl", "level"):
            unit, j = "flight_level", j + 1
        elif self.word(j, "altitude"):
            unit, j = "feet", j + 1
        value = self.num(j)
        if value is None or not value.isdigit() or (verb is None and unit is None):
            return None
        j += 1
        if self.word(j, "feet", "ft"):
            unit, j = "feet", j + 1
            if self.word(j, "altitude"):  # European phrasing: "four thousand feet altitude"
                j += 1
        number = int(value)
        if unit is None:
            # A bare number is read as feet only in US phraseology; ICAO requires the unit.
            if self.phraseology == "faa" and number >= 1000 and number % 100 == 0:
                unit = "feet"
            else:
                return self.add("unclear", i, j, f"An altitude whose unit was not said: {self.raw[self.units[i].start:self.units[j - 1].end]}")
        target = f"flight level {number:03d}" if unit == "flight_level" else f"{number:,} feet"
        lead = (verb or "").replace("level", "level at").strip()
        line = f"{lead.capitalize()} {'to ' if verb in {'climb', 'descend', 'climbing', 'descending', 'cleared'} else ''}{target}".strip()
        if not verb:
            line = target[0].upper() + target[1:]
        return self.add("altitude", i, j, line, value=number, unit=unit, action=verb)

    def heading(self, i: int) -> int | None:
        j, direction = i, None
        if self.seq(i, ("continue", "present", "heading")) or self.seq(i, ("continue", "on", "present", "heading")):
            j = self.seq(i, ("continue", "present", "heading")) or self.seq(i, ("continue", "on", "present", "heading"))
            return self.add("heading", i, j, "Keep the present heading", action="continue")
        if self.word(j, "turn") and self.word(j + 1, "left", "right") and self.num(j + 2) and self.word(j + 3, "degrees"):
            amount = int(self.num(j + 2))
            return self.add("heading", i, j + 4, f"Turn {self.units[j + 1].text} by {amount} degrees",
                            relative=amount, direction=self.units[j + 1].text)
        for words in (("fly", "present", "heading"), ("present", "heading")):
            end = self.seq(i, words)
            if end:
                return self.add("heading", i, end, "Keep the present heading", action="continue")
        if self.word(j, "turn"):
            j += 1
            if self.word(j, "left", "right"):
                direction, j = self.units[j].text, j + 1
            if self.word(j, "to"):
                j += 1
        elif self.word(j, "fly"):
            j += 1
        elif self.word(j, "left", "right") and self.word(j + 1, "heading"):
            direction, j = self.units[j].text, j + 1
        if not self.word(j, "heading"):
            return None
        value = self.num(j + 1)
        if value is None or not value.isdigit() or not 1 <= int(value) <= 360:
            return None
        j += 2
        if self.word(j, "degrees"):
            j += 1
        line = f"Turn {direction} to heading {int(value):03d}°" if direction else f"Fly heading {int(value):03d}°"
        return self.add("heading", i, j, line, value=int(value), direction=direction)

    def speed(self, i: int) -> int | None:
        for words, line in ((("no", "speed", "restriction"), "No speed restriction"),
                            (("no", "speed", "restrictions"), "No speed restrictions"),
                            (("speed", "your", "discretion"), "Speed at the pilot's discretion"),
                            (("resume", "normal", "speed"), "Resume normal speed"),
                            (("high", "speed", "approved"), "High speed approved")):
            end = self.seq(i, words)
            if end:
                return self.add("speed", i, end, line)
        j = i
        verb = None
        if self.word(j, "reduce", "increase", "maintain"):
            verb, j = self.units[j].text, j + 1
        has_speed = self.word(j, "speed")
        if has_speed:
            j += 1
            if self.word(j, "to"):
                j += 1
        value = self.num(j)
        if value is None or not value.isdigit():
            return None
        j += 1
        knots = self.word(j, "knots", "kts")
        if knots:
            j += 1
        if not (has_speed or knots):
            return None
        if self.word(j, "or", "and") and self.word(j + 1, "greater", "more", "less", "faster", "slower"):
            qualifier, j = f"{self.units[j].text} {self.units[j + 1].text}", j + 2
        else:
            qualifier = ""
        line = f"{(verb or 'speed').capitalize()} {'speed ' if verb else ''}{value} knots{(' ' + qualifier) if qualifier else ''}"
        return self.add("speed", i, j, line.replace("Speed speed", "Speed"), value=int(value), qualifier=qualifier or None)

    def direct(self, i: int) -> int | None:
        j = i
        if self.word(j, "proceed", "fly", "cleared"):
            j += 1
        if not self.word(j, "direct"):
            if self.word(i, "proceed") and self.word(i + 1, "to"):
                j = i + 2
                end = self.name_until(j, limit=2)
                if end == j:
                    return None
                point = self.raw[self.units[j].start:self.units[end - 1].end].upper()
                return self.add("direct", i, end, f"Proceed to {point}", point=point)
            return None
        j += 1
        if self.word(j, "to"):
            j += 1
        end = self.name_until(j, limit=2)
        if end == j:
            return None
        point = self.raw[self.units[j].start:self.units[end - 1].end].upper()
        return self.add("direct", i, end, f"Fly directly to {point}", point=point)

    def frequency(self, i: int) -> tuple[str, int] | None:
        value = self.num(i)
        if value is None:
            return None
        if re.fullmatch(r"1[1-3]\d\.\d{1,3}", value):
            return value, i + 1
        if re.fullmatch(r"1[1-3]\d\d{3}", value):  # "one two five nine six five" read without "decimal"
            return f"{value[:3]}.{value[3:]}", i + 1
        return None

    def contact(self, i: int) -> int | None:
        if not self.word(i, "contact", "monitor"):
            return None
        verb = self.units[i].text
        j = self.name_until(i + 1, limit=4)
        unit = self.raw[self.units[i + 1].start:self.units[j - 1].end].title() if j > i + 1 else None
        if self.word(j, "on"):
            j += 1
        freq = self.frequency(j)
        if freq:
            value, j = freq
            line = f"{verb.capitalize()} {unit + ' ' if unit else ''}on {value}"
            return self.add("contact", i, j, line, unit=unit, frequency=value)
        if unit:
            return self.add("contact", i, j, f"{verb.capitalize()} {unit}", unit=unit, frequency=None)
        return None

    def bare_frequency(self, i: int) -> int | None:
        freq = self.frequency(i)
        if not freq:
            return None
        return self.add("frequency", i, freq[1], f"Frequency {freq[0]}", frequency=freq[0])

    def facility(self, i: int) -> int | None:
        # A station is up to two name words followed by its type: "Kennedy tower", "New York approach".
        k = next((i + n for n in (1, 2) if i + n < len(self.units) and self.units[i + n].text in FACILITY_TYPES
                  and all(not u.number and u.text not in KEYWORDS for u in self.units[i:i + n])), None)
        if k is None and i < len(self.units) and self.units[i].text in FACILITY_TYPES:
            k = i
        if k is None:
            after_address = bool(self.clauses) and self.clauses[-1]["kind"] in {"callsign", "greeting"} \
                and i > 0 and self.clauses[-1]["span"][1] == self.units[i - 1].end
            if i < len(self.units) and self.units[i].text in STATIONS and (i in (0, len(self.units) - 1) or after_address):
                name = self.units[i].text.title()
                return self.add("facility", i, i + 1, f"Station: {name}", name=name)
            return None
        name = self.raw[self.units[i].start:self.units[k].end].title()
        if self.units[k].text == "radar" and self.word(k + 1, "contact") and not self.frequency(k + 2):
            # "Praha radar contact": the station name and "radar contact" share the word "radar".
            return self.add("radar_contact", i, k + 2, f"{name}: radar contact, the controller now sees the aircraft on radar",
                            name=name)
        return self.add("facility", i, k + 1, f"Station: {name}", name=name)

    def radar_contact(self, i: int) -> int | None:
        for words, line in ((("radar", "contact"), "Radar contact: the controller now sees the aircraft on radar"),
                            (("identified",), "Identified on radar")):
            end = self.seq(i, words)
            if end:
                return self.add("radar_contact", i, end, line)
        return None

    def squawk(self, i: int) -> int | None:
        if not self.word(i, "squawk", "squawking"):
            return None
        code = self.num(i + 1)
        if code and re.fullmatch(r"[0-7]{4}", code):
            meaning = EMERGENCY_SQUAWKS.get(code)
            line = f"Set transponder code {code}" + (f" ({meaning} code)" if meaning else "")
            j = self.add("squawk", i, i + 2, line, code=code)
            if meaning:
                self.flag(i, i + 2, f"Transponder code {code} is the {meaning} code")
            return j
        for words, line in ((("ident",), "Press the transponder ident button"), (("standby",), "Set the transponder to standby"),
                            (("mode", "charlie"), "Turn on altitude reporting")):
            end = self.seq(i + 1, words)
            if end:
                return self.add("squawk", i, end, line)
        return None

    def pressure(self, i: int) -> int | None:
        if not self.word(i, "qnh", "altimeter"):
            return None
        value = self.num(i + 1)
        if value is None:
            return None
        return self.add("pressure", i, i + 2, f"Pressure setting {self.units[i].text.upper() if self.units[i].text == 'qnh' else 'altimeter'} {value}",
                        value=value)

    def runway_clause(self, i: int) -> int | None:
        patterns = [
            (("cleared", "to", "land"), "Cleared to land"), (("cleared", "for", "take", "off"), "Cleared for takeoff"),
            (("cleared", "for", "takeoff"), "Cleared for takeoff"), (("cleared", "take", "off"), "Cleared for takeoff"),
            (("line", "up", "and", "wait"), "Line up and wait"), (("line", "up"), "Line up"),
            (("hold", "short", "of"), "Hold short of"), (("hold", "short"), "Hold short of"),
            (("vacate",), "Vacate"), (("land", "after"), "Land after"), (("cross",), "Cross"),
        ]
        hit = self.first_seq(i, [w for w, _ in patterns])
        j = None
        line = None
        if hit:
            j, words = hit
            line = dict(patterns)[words]
        if self.word(j if j is not None else i, "runway"):
            k = (j if j is not None else i) + 1
            rw = self.runway(k)
            if rw:
                value, end = rw
                return self.add("runway", i, end, f"{line + ' runway' if line else 'Runway'} {value}", runway=value)
        if hit:
            return self.add("runway", i, j, line)
        return None

    def approach(self, i: int) -> int | None:
        j = i
        if not self.word(j, "cleared"):
            return None
        j += 1
        kind = None
        if self.word(j, "ils", "rnav", "visual", "vor", "ndb", "rnp", "loc"):
            kind, j = self.units[j].text.upper(), j + 1
        if not self.word(j, "approach"):
            return None
        j += 1
        rw = None
        if self.word(j, "runway"):
            found = self.runway(j + 1)
            if found:
                rw, j = found
        line = f"Cleared for the {kind + ' ' if kind else ''}approach{f' to runway {rw}' if rw else ''}"
        return self.add("approach", i, j, line, approach=kind, runway=rw)

    def taxi(self, i: int) -> int | None:
        for words, line in ((("push", "and", "start", "approved"), "Pushback and engine start approved"),
                            (("push", "back", "approved"), "Pushback approved"), (("push", "approved"), "Pushback approved"),
                            (("start", "up", "approved"), "Engine start approved"), (("startup", "approved"), "Engine start approved")):
            end = self.seq(i, words)
            if end:
                return self.add("ground", i, end, line)
        if not self.word(i, "taxi"):
            return None
        j = i + 1
        while j < len(self.units) and j - i < 8 and self.units[j].text not in {"contact", "hold", "monitor", "report"} | PROBLEM_STARTS:
            j += 1
        return self.add("ground", i, j, f"Taxi instruction: {self.raw[self.units[i].start:self.units[j - 1].end]}")

    def open_ended(self, i: int, word: str, label: str, kind: str) -> int | None:
        if not self.word(i, word):
            return None
        j = i + 1
        while j < len(self.units) and j - i < 8 and self.units[j].text not in (KEYWORDS | PROBLEM_STARTS) - {"runway", "approach", "and"}:
            j += 1
        if j == i + 1:
            return None
        return self.add(kind, i, j, f"{label}: {self.raw[self.units[i + 1].start:self.units[j - 1].end]}")

    def social(self, i: int) -> int | None:
        for options, kind, label in ((GREETINGS, "greeting", "Greeting"), (FAREWELLS, "farewell", "Goodbye"),
                                     (THANKS, "thanks", "Thanks")):
            hit = self.first_seq(i, options)
            if hit:
                return self.add(kind, i, hit[0], label)
        hit = self.first_seq(i, ACKS)
        if hit:
            return self.add("acknowledgement", i, hit[0], ACKS[hit[1]])
        return None

    def dialogue(self, i: int) -> int | None:
        fixed = ((("go", "ahead"), "Go ahead: send your message"), (("standby",), "Wait"), (("stand", "by"), "Wait"),
                 (("how", "do", "you", "read"), "Asks how well the radio is heard"),
                 (("how", "do", "you", "read", "me"), "Asks how well the radio is heard"),
                 (("loud", "and", "clear"), "Hears the radio clearly"),
                 (("read", "you", "five"), "Hears the radio clearly"),
                 (("resume", "own", "navigation"), "Resume own navigation: the aircraft navigates itself again"),
                 (("clear", "of", "traffic"), "Clear of traffic"), (("ok",), "Okay"), (("okay",), "Okay"),
                 (("ready", "for", "departure"), "Ready for departure"), (("ready",), "Ready"))
        hit = self.first_seq(i, [w for w, _ in fixed])
        if hit:
            return self.add("dialogue", i, hit[0], dict(fixed)[hit[1]])
        for word, label, kind in (("request", "Request", "request"), ("confirm", "Asks to confirm", "question"),
                                  ("continue", "Continue", "instruction_other"), ("vectoring", "Vectoring", "instruction_other"),
                                  ("vectors", "Vectors", "instruction_other"), ("inbound", "Inbound", "instruction_other"),
                                  ("cleared", "Cleared", "instruction_other")):
            if self.word(i, word):
                j = i + 1
                while j < len(self.units) and j - i < 7 and self.units[j].text not in (KEYWORDS | PROBLEM_STARTS) - {"level", "flight", "runway", "for"}:
                    j += 1
                detail = self.raw[self.units[i + 1].start:self.units[j - 1].end] if j > i + 1 else ""
                return self.add(kind, i, j, f"{label}{': ' + detail if detail else ''}")
        if self.word(i, "level") and self.word(i + 1, "by"):
            end = self.name_until(i + 2, limit=2)
            if end > i + 2:
                return self.add("instruction_other", i, end, f"Be level by {self.raw[self.units[i + 2].start:self.units[end - 1].end].upper()}")
        if self.word(i, "for"):
            end = self.name_until(i + 1, limit=3)
            if end > i + 1:
                return self.add("reason", i, end, f"Reason given: {self.raw[self.units[i + 1].start:self.units[end - 1].end]}")
        return None

    def problem(self, i: int) -> int | None:
        hit = self.first_seq(i, PROBLEMS)
        if not hit:
            return None
        words = " ".join(hit[1])
        if words == "say again":
            return self.add("say_again", i, hit[0], "Asks for the message to be repeated")
        j = self.flag(i, hit[0], None)
        return j

    def flag(self, i: int, j: int, note: str | None) -> int:
        words = self.raw[self.units[i].start:self.units[j - 1].end]
        line = note or f"Possible problem mentioned, in these exact words: “{words}”"
        return self.add("problem", i, j, line, flag=True)

    def correction(self, i: int) -> int | None:
        if self.word(i, "negative"):
            return self.add("negative", i, i + 1, "Says no. What it refers to depends on the earlier exchange.", flag=True)
        if self.word(i, "correction", "disregard"):
            return self.add("correction", i, i + 1,
                            "The speaker corrected themselves. Check which value they meant by listening.", flag=True)
        return None

    def condition(self, i: int) -> int | None:
        for words in (("when", "ready"), ("after", "passing"), ("until", "further", "advised"), ("until",), ("after",)):
            end = self.seq(i, words)
            if end:
                return self.add("condition", i, end, f"Condition: {' '.join(words)}", flag=True)
        return None

    def parse(self) -> dict:
        order = [self.problem, self.correction, self.radar_contact, self.approach, self.runway_clause, self.altitude,
                 self.heading, self.speed, self.direct, self.contact, self.squawk, self.pressure, self.taxi,
                 lambda i: self.open_ended(i, "report", "Report", "report"),
                 lambda i: self.open_ended(i, "expect", "Expect", "expect"),
                 lambda i: self.open_ended(i, "traffic", "Traffic information", "traffic"),
                 self.condition, self.social, self.dialogue, self.bare_frequency]
        unmatched: list[list[int]] = []
        last_unmatched = -2
        i = 0
        if self.units:
            i = self.callsign_at(0) or self.registration_at(0) or 0
        while i < len(self.units):
            if self.word(i, "and", "then", "to", "please", "now", "on"):
                i += 1
                continue
            nxt = next((j for step in order if (j := step(i))), None)
            if nxt is None and self.callsign is None:
                nxt = self.callsign_at(i)
            if nxt is None and (j := self.facility(i)):
                nxt = j
            if nxt is None:
                if unmatched and last_unmatched == i - 1:
                    unmatched[-1][1] = self.units[i].end
                else:
                    unmatched.append([self.units[i].start, self.units[i].end])
                last_unmatched = i
                i += 1
            else:
                i = nxt
        words = sum(1 for _ in self.units)
        matched = sum(1 for u in self.units if any(c["span"][0] <= u.start and u.end <= c["span"][1] for c in self.clauses))
        return {
            "clauses": self.clauses,
            "unmatched": [{"span": span, "words": self.raw[span[0]:span[1]]} for span in unmatched],
            "flags": [c for c in self.clauses if c.get("flag")],
            "callsign": self.callsign,
            "coverage": round(matched / words, 3) if words else 0.0,
        }


INSTRUCTIONS = {"altitude", "heading", "speed", "direct", "contact", "squawk", "pressure", "runway", "approach",
                "ground", "report", "expect"}


def understand(text: str, speaker_role: str = "unknown", phraseology: str = "icao") -> dict:
    """Split a transmission into clauses with spans and plain-English lines; list what was not understood."""
    result = Parser(text, phraseology).parse()
    clauses = result["clauses"]
    instructions = [c for c in clauses if c["kind"] in INSTRUCTIONS]
    complete = bool(text.strip()) and not result["unmatched"] and not any(c["kind"] == "unclear" for c in clauses)
    if speaker_role != "controller":
        for clause in clauses:
            if clause["kind"] == "callsign":  # A pilot or unknown speaker names their own aircraft.
                clause["line"] = f"Aircraft {clause['written']}"
    who = {"controller": "The controller", "pilot": "The pilot"}.get(speaker_role, "The speaker")
    target = result["callsign"]["written"] if result["callsign"] else None
    if instructions and speaker_role == "controller" and target:
        summary = f"{who} gives {target} {len(instructions)} instruction{'s' if len(instructions) > 1 else ''}."
    elif speaker_role == "pilot" and target:
        summary = f"{who} of {target} speaks: {len(clauses) - 1} part{'s' if len(clauses) != 2 else ''}."
    else:
        summary = f"{who} says {len(clauses)} recognised part{'s' if len(clauses) != 1 else ''}."
    if result["flags"]:
        summary += " Something to check is flagged below."
    return {**result, "complete": complete, "summary": summary, "instruction_count": len(instructions)}


SOCIAL = {"greeting", "farewell", "thanks"}


def direction(understanding: dict) -> dict:
    """Who is talking to whom, from where the callsign sits. A disclosed, unverified phrasing rule.

    Controllers open with the aircraft's callsign; pilots call a station first
    ("Kennedy tower, Delta 405") or end a readback with their own callsign.
    Anything else, including garbled words before the callsign, stays unknown.
    """
    clauses, callsign = understanding["clauses"], understanding["callsign"]
    unknown = {"speaker": "unknown", "aircraft": None, "aircraft_written": None, "station": None,
               "rule": "phrasing_rule_unverified"}
    if not callsign:
        return unknown
    start, end = callsign["span"]
    station = next((c.get("name") for c in clauses if c["kind"] in {"facility", "radar_contact"} and c.get("name")), None)
    before = [c for c in clauses if c["span"][1] <= start and c["kind"] not in SOCIAL]
    after = [c for c in clauses if c["span"][0] >= end and c["kind"] not in SOCIAL]
    noise_before = any(u["span"][1] <= start for u in understanding["unmatched"])
    noise_after = any(u["span"][0] >= end for u in understanding["unmatched"])
    found = {**unknown, "aircraft": callsign["designator"], "aircraft_written": callsign["written"], "station": station}
    if before and before[0]["kind"] == "facility" and not noise_before:
        return {**found, "speaker": "pilot"}  # "Kennedy tower, Delta 405, ready"
    if not before and not noise_before and (after or noise_after):
        return {**found, "speaker": "controller"}  # "Delta 405, cross runway 22 right"
    if before and not after and not noise_after:
        return {**found, "speaker": "pilot"}  # "cross runway 22 right, Delta 405"
    return {**found, "speaker": "unknown"}


# Every clause kind except purely social ones appears in a complete explanation's sentence.
SOCIAL_KINDS = {"callsign", "facility", "greeting", "farewell", "thanks"}


def combine(analysis: dict, understanding: dict, speaker_role: str) -> dict:
    """Merge the strict single-instruction result with clause-level understanding.

    The strict result stands when it explains. Otherwise a complete explanation is
    given only if every word belongs to a clause, a controller addresses a callsign,
    at least one instruction was found, and nothing is flagged or unclear. Anything
    less keeps the strict status and reason; the clauses are still returned.
    """
    merged = {**analysis, "understanding": understanding}
    if analysis["status"] == "explained":
        return merged
    clauses = understanding["clauses"]
    flagged = understanding["flags"] or any(c["kind"] in {"unclear", "correction", "condition", "negative"} for c in clauses)
    callsign = understanding["callsign"]
    spoken = [c for c in clauses if c["kind"] not in SOCIAL_KINDS]
    if understanding["complete"] and speaker_role == "pilot" and callsign and spoken and not flagged:
        # A pilot's words are reported as theirs, never as a new controller instruction.
        lines = [c["line"][0].lower() + c["line"][1:] for c in spoken]
        merged.update({
            "status": "explained", "reason_code": None, "reason": None,
            "callsign": {"raw": callsign["raw"], "span": callsign["span"], "written": callsign["written"],
                         "designator": callsign["designator"]},
            "commands": [], "glossary": [],
            "explanation": f"The pilot of {callsign['written']} says: {'; '.join(lines)}.",
        })
        return merged
    if not (understanding["complete"] and speaker_role == "controller" and callsign
            and understanding["instruction_count"] and not flagged):
        if understanding["flags"]:
            merged["reason"] = (f"{analysis['reason']} A possible problem is mentioned; listen to the recording."
                                if analysis.get("reason") else analysis.get("reason"))
        return merged
    lines = [c["line"][0].lower() + c["line"][1:] for c in clauses if c["kind"] not in SOCIAL_KINDS]
    kinds = {c["kind"] for c in clauses}
    glossary = [entry for kind, entry in GLOSSARY_BY_KIND.items() if kind in kinds]
    merged.update({
        "status": "explained", "reason_code": None, "reason": None,
        "callsign": {"raw": callsign["raw"], "span": callsign["span"], "written": callsign["written"],
                     "designator": callsign["designator"]},
        "commands": [],
        "explanation": f"The controller tells {callsign['written']}: {'; '.join(lines)}.",
        "glossary": glossary,
    })
    return merged


GLOSSARY_BY_KIND = {
    "pressure": {"term": "QNH", "definition": "The altimeter setting that makes the altimeter read the height above mean sea level.",
                 "source": "https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/glossary-q.html"},
    "squawk": {"term": "Squawk", "definition": "Activate a specific transponder code, mode, or function.",
               "source": "https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/glossary-s.html"},
    "radar_contact": {"term": "Radar contact", "definition": "The aircraft is identified on the controller's radar display.",
                      "source": "https://www.faa.gov/air_traffic/publications/atpubs/pcg_html/glossary-r.html"},
}
