"""Live ATC feeds: one upstream connection per feed, split into transmissions, transcribed locally.

A feed is configured in a private JSON file inside the data root (see
`load_feeds`). Every feed names a permission file that must exist; without it
the feed is refused. ffmpeg opens the source once and writes two outputs:
16 kHz PCM for transmission detection and MP3 for the operator's own browser on
the loopback server. Nothing is rebroadcast beyond this machine.

The feed starts when the first listener connects and stops a minute after the
last one leaves, so the upstream service sees no idle connections.
"""

import array
import json
import math
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from atc_contracts import resolve_file, sha256_file

from .explain import CALLSIGN, SPOKEN_CALLSIGN, SPOKEN_FORM, explain, spoken_callsign
from .understand import combine, direction, readable, turns, understand
from .local_asr import DECODING, DEMO_MODEL, DEMO_REVISION, LIVE_DECODING

RATE = 16000
FRAME = 320  # 20 ms of 16-bit mono samples
MIN_LEVEL = 150.0  # RMS floor for "speech"; the adaptive noise floor raises it on noisy feeds
# Loopback capture levels vary with the source, and a fixed gain clipped real LiveATC audio
# (crackling). Dynamic normalisation lifts quiet audio and caps peaks at 70% of full scale.
DEVICE_GAIN = "dynaudnorm=f=200:g=11:p=0.7:m=6"
IDLE_STOP_S = 60.0
PARTIAL_EVERY_S = 1.2
USER_AGENT = "ATC-Plain-English/0.1 (non-commercial student research; LiveATC permission on file)"
FEED_ID = re.compile(r"[a-z0-9][a-z0-9_-]{1,40}")


LISTEN_URL = re.compile(r"https://www\.liveatc\.net/[A-Za-z0-9_./?=&%-]{1,200}")


AUDIENCES = ("team", "public")


def public_approval(root: Path, feed: dict) -> dict:
    """Check that a feed's permission record approves the hosted deployment's uses for this feed id.

    The record is JSON in the data root. It must list the feed id under "feeds", name the
    "audience" the grant covers ("team" or "public"), and set "server_transcription" and
    "transcript_delivery" to "approved". A feed that asks for "rebroadcast" also needs
    "audio_delivery": "approved". Anything else fails closed.
    """
    path = resolve_file(root, feed["permission"])
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"Feed {feed['id']!r}: its permission record is not JSON") from error
    if not isinstance(record, dict) or feed["id"] not in (record.get("feeds") or []):
        raise ValueError(f"Feed {feed['id']!r}: its permission record does not list this feed")
    if record.get("audience") not in AUDIENCES:
        raise ValueError(f"Feed {feed['id']!r}: its permission record must name an audience (team or public)")
    for use in ("server_transcription", "transcript_delivery"):
        if record.get(use) != "approved":
            raise ValueError(f"Feed {feed['id']!r}: {use} is not approved in its permission record")
    if feed.get("rebroadcast") and record.get("audio_delivery") != "approved":
        raise ValueError(f"Feed {feed['id']!r}: rebroadcast needs audio_delivery approved in its permission record")
    return record


def load_feeds(root: Path, config: Path, public: bool = False) -> list[dict]:
    """Read the private feed list. Each feed must point to retained permission evidence.

    With public=True (the hosted server), every feed must also be approved for server-side
    transcription and transcript delivery by feed id, and must come from a stream, not a device.
    """
    feeds = json.loads(config.read_text(encoding="utf-8"))
    checked = []
    for feed in feeds:
        missing = {"id", "kind", "name", "airport", "source", "region", "phraseology", "permission", "credit"} - feed.keys()
        if missing:
            raise ValueError(f"Feed is missing {sorted(missing)}")
        if not FEED_ID.fullmatch(feed["id"]) or feed["phraseology"] not in {"icao", "faa"}:
            raise ValueError(f"Feed {feed['id']!r} has an invalid id or phraseology")
        resolve_file(root, feed["permission"])  # Fails closed when the evidence is absent.
        if feed.get("listen_url") and not LISTEN_URL.fullmatch(feed["listen_url"]):
            raise ValueError(f"Feed {feed['id']!r}: listen_url must be a LiveATC.net page")
        if public:
            if feed["source"].startswith("device:"):
                raise ValueError(f"Feed {feed['id']!r}: the public server takes stream feeds only")
            record = public_approval(root, feed)
            feed = {**feed, "rebroadcast": bool(feed.get("rebroadcast")), "audience": record["audience"]}
        else:
            feed = {k: v for k, v in feed.items() if k != "rebroadcast"}
        if feed.get("external_processing"):
            if feed["external_processing"] != "chatgpt_transcript_text" or not feed.get("external_processing_basis"):
                raise ValueError(f"Feed {feed['id']!r}: external processing needs a known kind and a recorded basis")
            resolve_file(root, feed["external_processing_basis"])
        source = feed["source"]
        remote = source.startswith(("http://", "https://"))
        # "device:<name>" records a Mac audio input, e.g. BlackHole carrying a feed the operator is listening to.
        device = source.startswith("device:")
        # Only real radio is "live". A local file is a stand-in and is never linked to aircraft.
        if feed["kind"] != ("live" if remote or device else "standin"):
            raise ValueError(f"Feed {feed['id']!r}: kind must be 'live' for stream URLs and devices, 'standin' for files")
        if not remote and not device:
            feed = {**feed, "source": str(resolve_file(root, source))}
        checked.append(feed)
    return checked


def audio_device_index(ffmpeg: str, name: str) -> int:
    """Find a macOS audio input by name; indexes change when headphones or apps add devices."""
    listing = subprocess.run([ffmpeg, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                             capture_output=True, text=True).stderr
    audio = listing.split("audio devices:", 1)[-1]
    for line in audio.splitlines():
        match = re.search(r"\[(\d+)\] (.+)$", line)
        if match and match[2].strip() == name:
            return int(match[1])
    raise OSError(f"Audio device {name!r} was not found")


def audio_output(ffmpeg: str, preference: str | None = None) -> tuple[int, str] | None:
    """Pick where the app plays device-captured audio: never BlackHole or a multi-output device.

    Uses ATC_MONITOR_OUTPUT (a device name) when set; otherwise Bluetooth headphones, then the
    built-in speakers. Bluetooth devices often have no name in ffmpeg's list, only a UID ending ":output".
    """
    listing = subprocess.run([ffmpeg, "-hide_banner", "-f", "lavfi", "-i", "anullsrc", "-t", "0.05",
                              "-f", "audiotoolbox", "-list_devices", "true", "-"], capture_output=True, text=True).stderr
    devices = []
    for line in listing.splitlines():
        match = re.search(r"\[(\d+)\]\s+(.*), (\S+)$", line)
        if match:
            devices.append((int(match[1]), match[2].strip(), match[3]))
    usable = [d for d in devices if "BlackHole" not in d[1] and "Multi-Output" not in d[1]
              and "Microphone" not in d[1] and not d[2].endswith(":input")]
    if preference:
        chosen = next((d for d in usable if d[1] == preference or d[2] == preference), None)
    else:
        chosen = next((d for d in usable if d[2].endswith(":output")), None) or \
            next((d for d in usable if d[1] == "MacBook Pro Speakers"), None)
    if not chosen:
        return None
    return chosen[0], chosen[1] if chosen[1] != "(null)" else "Bluetooth headphones"


CAPTURE_SOURCE = Path(__file__).resolve().parents[2] / "tools" / "macos_capture" / "capture.swift"
CAPTURE_CACHE = Path.home() / ".cache" / "atc-cast"


def capture_helper(source: Path = CAPTURE_SOURCE, cache: Path = CAPTURE_CACHE) -> Path | None:
    """Build (once per source revision) and return the native macOS capture helper, or None.

    ffmpeg's avfoundation input lost about 16% of BlackHole audio in small chunks; the helper
    lost none over the same 30 s. Without swiftc the app falls back to ffmpeg.
    """
    swiftc = shutil.which("swiftc")
    if not (swiftc and source.is_file()):
        return None
    binary = cache / f"atc-capture-{sha256_file(source)[:12]}"
    if not binary.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        built = subprocess.run([swiftc, "-O", str(source), "-o", str(binary)], capture_output=True, text=True)
        if built.returncode != 0:
            return None
    return binary


class Monitor:
    """Plays a feed's 16 kHz PCM on headphones or speakers in its own ffmpeg process.

    Playback never blocks transcription: audio goes through a bounded queue, and a
    playback process that stalls (an AirPods route change hung it, and with it the
    whole capture) is killed and restarted on the current device.
    """

    QUEUE_CHUNKS = 40  # about 5 s of 4 KiB chunks

    def __init__(self, ffmpeg: str, preference: str | None):
        self.ffmpeg, self.preference = ffmpeg, preference
        self.chunks: queue.Queue = queue.Queue(maxsize=self.QUEUE_CHUNKS)
        self.process: subprocess.Popen | None = None
        self.device: tuple[int, str] | None = audio_output(ffmpeg, preference)
        self.running = True
        threading.Thread(target=self._play, name="monitor", daemon=True).start()

    def feed(self, chunk: bytes) -> None:
        try:
            self.chunks.put_nowait(chunk)
        except queue.Full:
            self._restart()  # Playback is stuck; drop it, never the capture.

    def stop(self) -> None:
        self.running = False
        self._restart()
        try:
            self.chunks.put_nowait(None)  # Wake the player thread so it exits.
        except queue.Full:
            pass

    def _restart(self) -> None:
        process = self.process
        if process and process.poll() is None:
            process.kill()
        while not self.chunks.empty():
            try:
                self.chunks.get_nowait()
            except queue.Empty:
                break

    def _play(self) -> None:
        while self.running:
            self.device = audio_output(self.ffmpeg, self.preference)
            if not self.device:
                time.sleep(3)
                continue
            try:
                self.process = subprocess.Popen(
                    [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
                     "-i", "pipe:0", "-f", "audiotoolbox", "-audio_device_index", str(self.device[0]), "-"],
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                time.sleep(3)
                continue
            try:
                while self.running and (chunk := self.chunks.get()) is not None:
                    self.process.stdin.write(chunk)
                    self.process.stdin.flush()
            except (BrokenPipeError, OSError, ValueError):
                pass
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait()
            time.sleep(0.5)


class Segmenter:
    """Energy-based transmission detector for airband audio, squelched or hissy.

    The noise floor is the 10th-percentile level over the last 5 s, updated all the
    time, so a feed with continuous hiss (LiveATC through BlackHole) still splits.
    A transmission starts after 60 ms above three times the floor (keeping 300 ms
    of pre-roll) and ends after 0.4 s below it. Less than 0.4 s between the first
    and last loud frame is a squelch burst and is ignored; a segment longer than
    15 s is cut so a stuck carrier cannot hold the queue.

    Squelched feeds (LiveATC) go digitally silent, exact zeros, the moment a carrier
    drops. 60 ms of that ends a transmission at once, so a reply that starts 0.1 s
    after the previous speaker is still its own transmission.
    """

    HISTORY = 250       # frames of level history (5 s)
    # Measured on JFK audio: gaps between speakers 0.40-0.58 s, pauses within a sentence 0.16-0.34 s.
    END_QUIET = 20      # frames of quiet that end a transmission (0.4 s)
    MAX_SECONDS = 15
    SQUELCH_FRAMES = 3  # 60 ms of digital silence = the carrier dropped

    def __init__(self, on_start: Callable, on_audio: Callable, on_end: Callable):
        self.on_start, self.on_audio, self.on_end = on_start, on_audio, on_end
        self.floor = MIN_LEVEL / 3
        self.history: list[float] = []
        self.active = False
        self.loud = 0
        self.quiet = 0
        self.preroll: list[bytes] = []
        self.frames: list[bytes] = []
        self.pending = b""
        self.position = 0  # samples seen
        self.silent = 0    # consecutive digitally silent frames

    @staticmethod
    def rms(frame: bytes) -> float:
        samples = array.array("h", frame)
        return math.sqrt(sum(s * s for s in samples) / max(1, len(samples)))

    def feed(self, data: bytes) -> None:
        self.pending += data
        size = FRAME * 2
        while len(self.pending) >= size:
            frame, self.pending = self.pending[:size], self.pending[size:]
            self._frame(frame)

    def _track_floor(self, level: float) -> None:
        self.history.append(level)
        if len(self.history) > self.HISTORY:
            del self.history[0]
        if len(self.history) % 25 == 0 or len(self.history) < 25:
            ordered = sorted(self.history)
            self.floor = ordered[len(ordered) // 10]

    def _frame(self, frame: bytes) -> None:
        self.position += FRAME
        samples = array.array("h", frame)
        digital_silence = max(map(abs, samples), default=0) <= 1
        self.silent = self.silent + 1 if digital_silence else 0
        level = self.rms(frame)
        self._track_floor(level)  # On a squelched feed the floor is zero and MIN_LEVEL applies.
        threshold = max(self.floor * 3.0, MIN_LEVEL)
        if not self.active:
            self.preroll = (self.preroll + [frame])[-15:]
            self.loud = self.loud + 1 if level > threshold else 0
            if self.loud >= 3:
                self.active, self.quiet = True, 0
                self.frames = list(self.preroll)
                self.speech_from = len(self.frames) - 3
                self.speech_to = len(self.frames)
                self.on_start(self.position / RATE)
            return
        self.frames.append(frame)
        self.on_audio(lambda: b"".join(self.frames))
        self.quiet = self.quiet + 1 if level <= threshold else 0
        if level > threshold:
            self.speech_to = len(self.frames)
        seconds = len(self.frames) * FRAME / RATE
        if self.quiet >= self.END_QUIET or seconds >= self.MAX_SECONDS or self.silent >= self.SQUELCH_FRAMES:
            audio = b"".join(self.frames[: len(self.frames) - min(self.quiet, 20)])
            voiced = (self.speech_to - self.speech_from) * FRAME / RATE
            self.active, self.loud, self.preroll, self.frames = False, 0, [], []
            self.on_end(audio if voiced >= 0.4 else None)


def phrasing_role(text: str, phraseology: str) -> str:
    """Disclosed, unverified rule: a transmission that opens with a callsign is treated as the controller.

    Pilots usually end with their callsign ("descend and maintain 4,000, Delta 412").
    Anything else is `unknown`, which the explanation step withholds as uncertain.
    """
    callsign = (f"(?:{CALLSIGN}|{SPOKEN_FORM})" if phraseology == "icao"
                else f"(?:{CALLSIGN}|{SPOKEN_CALLSIGN}|{SPOKEN_FORM})")
    return "controller" if re.match(rf"[ \t]*{callsign}(?:,|[ \t])", text) else "unknown"


def write_wav(path: Path, pcm: bytes) -> None:
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(RATE)
        writer.writeframes(pcm)


class LiveFeed:
    """One upstream feed shared by every local listener."""

    def __init__(self, feed: dict, run_root: Path, recognize: Callable, lock: threading.Lock,
                 ffmpeg: str | None = None, context: Callable[[], list[str]] | None = None):
        self.config = feed
        self.id = feed["id"]
        self.run_root = run_root / self.id
        self.recognize = recognize
        # Callsigns of aircraft near the feed right now (from ADS-B), used to prime the recognizer.
        self.context = context
        self.inference_lock = lock
        self.ffmpeg = ffmpeg or shutil.which("ffmpeg")
        self.lock = threading.Lock()
        self.subscribers: set[queue.Queue] = set()
        self.listeners: set[queue.Queue] = set()
        self.pcm_listeners: set[queue.Queue] = set()
        self.process: subprocess.Popen | None = None
        self.idle_since: float | None = None
        self.jobs: queue.Queue = queue.Queue(maxsize=32)
        self.state = "stopped"
        self.sequence = 0
        self.current: dict | None = None

    def describe(self) -> dict:
        keys = ("id", "name", "airport", "airports", "region", "phraseology", "credit", "frequencies", "relay",
                "listen_url")
        capture = "device" if self.config["source"].startswith("device:") else "stream"
        helper = "native" if getattr(self, "capture", None) else "ffmpeg"
        player = getattr(self, "player", None)
        monitor = player.device if player else None
        return {**{k: self.config.get(k) for k in keys}, "kind": self.config["kind"], "state": self.state,
                "capture": capture, "capture_with": helper if capture == "device" else None, "plays_on": monitor[1] if monitor else None,
                "chatgpt": self.chatgpt_allowed(), "rebroadcast": bool(self.config.get("rebroadcast")),
                "model": {"name": getattr(self.recognize, "name", None), "label": getattr(self.recognize, "label", None),
                          "model": getattr(self.recognize, "model", None)}}

    def chatgpt_allowed(self) -> bool:
        """Transcript text may go to the listener's ChatGPT plan only when the feed opts in with a recorded basis."""
        # load_feeds has already resolved the basis file and refused the feed if it was missing.
        return self.config.get("external_processing") == "chatgpt_transcript_text" \
            and bool(self.config.get("external_processing_basis"))

    def record(self, day: str, run_id: str) -> dict | None:
        """A saved live run record, or None."""
        if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) and re.fullmatch(r"[0-9a-f]{32}", run_id)):
            return None
        try:
            return json.loads((self.run_root / day / f"{run_id}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    # ---- listeners ----
    def subscribe(self) -> queue.Queue:
        inbox: queue.Queue = queue.Queue(maxsize=128)
        with self.lock:
            self.subscribers.add(inbox)
            inbox.put({"type": "status", "feed": self.id, "state": self.state})
            if self.current:
                inbox.put(self.current)
            self._ensure_running()
        return inbox

    def unsubscribe(self, inbox: queue.Queue) -> None:
        with self.lock:
            self.subscribers.discard(inbox)
            self.listeners.discard(inbox)
            self.pcm_listeners.discard(inbox)
            if not self.subscribers and not self.listeners and not self.pcm_listeners:
                self.idle_since = time.monotonic()

    def listen(self) -> queue.Queue:
        """MP3 bytes for the operator's own browser on this machine."""
        inbox: queue.Queue = queue.Queue(maxsize=256)
        with self.lock:
            self.listeners.add(inbox)
            self._ensure_running()
        return inbox

    def listen_pcm(self) -> queue.Queue:
        """16 kHz mono 16-bit PCM as it is decoded, for low-latency playback in the page.

        The MP3 relay sits several seconds behind because browsers buffer streamed MP3; this
        stream is played through Web Audio with a ~0.25 s buffer, so audio comes before the text.
        """
        inbox: queue.Queue = queue.Queue(maxsize=64)  # about 8 s
        with self.lock:
            self.pcm_listeners.add(inbox)
            self._ensure_running()
        return inbox

    def _share_pcm(self, chunk: bytes) -> None:
        with self.lock:
            for inbox in list(self.pcm_listeners):
                if inbox.full():
                    try:
                        inbox.get_nowait()  # A slow page loses its own oldest audio, never the capture.
                    except queue.Empty:
                        pass
                inbox.put_nowait(chunk)

    def _publish(self, event: dict) -> None:
        with self.lock:
            if event["type"] == "start":
                self.current = event
            elif event["type"] in {"final", "dropped"}:
                self.current = None
            for inbox in list(self.subscribers):
                try:
                    inbox.put_nowait(event)
                except queue.Full:
                    self.subscribers.discard(inbox)

    def _status(self, state: str, detail: str | None = None) -> None:
        self.state = state
        self._publish({"type": "status", "feed": self.id, "state": state, "detail": detail})

    # ---- upstream ----
    def _ensure_running(self) -> None:
        self.idle_since = None
        if self.state in {"starting", "on", "reconnecting"}:
            return
        if not self.ffmpeg:
            self.state = "error"
            return
        self.state = "starting"
        self.capture = None
        threading.Thread(target=self._run, name=f"feed-{self.id}", daemon=True).start()
        threading.Thread(target=self._work, name=f"asr-{self.id}", daemon=True).start()

    def _command(self, mp3_fd: int, monitor_fd: int | None = None) -> list[str]:
        source = self.config["source"]
        command = [self.ffmpeg, "-hide_banner", "-loglevel", "error"]
        if source.startswith("device:"):
            if self.capture:  # Native helper writes 16 kHz mono PCM to ffmpeg's stdin.
                command += ["-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:0"]
            else:
                index = audio_device_index(self.ffmpeg, source.removeprefix("device:"))
                command += ["-nostdin", "-f", "avfoundation", "-i", f":{index}"]
            command += ["-af", DEVICE_GAIN, "-ac", "1", "-ar", str(RATE),
                        "-f", "s16le", "pipe:1", "-ac", "1", "-b:a", "48k", "-f", "mp3", f"pipe:{mp3_fd}"]
            if monitor_fd is not None:  # What the listener hears: before the leveller, at natural loudness.
                command += ["-ac", "1", "-ar", str(RATE), "-f", "s16le", f"pipe:{monitor_fd}"]
            return command
        command.append("-nostdin")
        if source.startswith(("http://", "https://")):
            command += ["-user_agent", USER_AGENT, "-reconnect", "1", "-reconnect_streamed", "1",
                        "-reconnect_delay_max", "30"]
        else:
            command += ["-re", "-stream_loop", "-1"]  # Stand-in files play in real time.
        return command + ["-i", source, "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1",
                          "-ac", "1", "-b:a", "48k", "-f", "mp3", f"pipe:{mp3_fd}"]

    def _stopped_by_idle(self) -> bool:
        with self.lock:
            return self.idle_since is not None and time.monotonic() - self.idle_since > IDLE_STOP_S

    def _run(self) -> None:
        backoff = 5.0
        while True:
            read_fd, write_fd = os.pipe()
            helper = None
            device = self.config["source"].startswith("device:")
            self.capture = capture_helper() if device else None
            # The app plays device feeds itself on a real output (the browser tab is feeding BlackHole),
            # from its own unleveled ffmpeg output so the listener hears natural loudness.
            monitoring = device and self.config.get("monitor", True)
            tap_read, tap_write = os.pipe() if monitoring else (None, None)
            passed = (write_fd,) + ((tap_write,) if monitoring else ())
            try:
                if self.capture:
                    helper = subprocess.Popen([str(self.capture), self.config["source"].removeprefix("device:"), str(RATE)],
                                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                process = subprocess.Popen(self._command(write_fd, monitor_fd=tap_write),
                                           stdin=helper.stdout if helper else subprocess.DEVNULL,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=passed)
                if helper:
                    helper.stdout.close()  # ffmpeg owns the read end now.
            except OSError as error:
                if helper:
                    helper.kill()
                for fd in (read_fd, write_fd, tap_read, tap_write):
                    if fd is not None:
                        os.close(fd)
                self._status("error", str(error))
                return
            os.close(write_fd)
            if monitoring:
                os.close(tap_write)
            self.process = process
            self._status("on")
            mp3 = threading.Thread(target=self._fan_out, args=(read_fd,), daemon=True)
            mp3.start()
            segmenter = Segmenter(self._on_start, self._on_audio, self._on_end)
            self.player = Monitor(self.ffmpeg, os.environ.get("ATC_MONITOR_OUTPUT")) \
                if monitoring else None
            if monitoring:  # Always drained, so a missing player never stalls ffmpeg.
                threading.Thread(target=self._monitor_tap, args=(tap_read,), daemon=True).start()
            while chunk := process.stdout.read(4096):
                segmenter.feed(chunk)
                self._share_pcm(chunk)
                if self._stopped_by_idle():
                    process.terminate()
                    break
            process.wait()
            if self.player:
                self.player.stop()
                self.player = None
            error = process.stderr.read().decode(errors="replace").strip()[-300:]
            if helper:
                helper.terminate()
                helper.wait()
                helper_error = helper.stderr.read().decode(errors="replace").strip()
                error = error or helper_error[-300:]
            if self._stopped_by_idle():
                self._status("stopped")
                self.jobs.put(None)
                return
            self._status("reconnecting", error or "The stream ended.")
            time.sleep(backoff)
            backoff = min(backoff * 2, 120.0)

    def _monitor_tap(self, fd: int) -> None:
        with os.fdopen(fd, "rb") as stream:
            while chunk := stream.read(4096):
                player = self.player
                if player:
                    player.feed(chunk)

    def _fan_out(self, fd: int) -> None:
        with os.fdopen(fd, "rb") as stream:
            while chunk := stream.read(2048):
                with self.lock:
                    for inbox in list(self.listeners):
                        try:
                            inbox.put_nowait(chunk)
                        except queue.Full:
                            pass

    # ---- transmissions ----
    def _on_start(self, at_s: float) -> None:
        self.sequence += 1
        self.last_partial = time.monotonic()
        self._publish({"type": "start", "feed": self.id, "sequence": self.sequence, "origin": self.config["kind"],
                       "started_at": time.time()})

    def _on_audio(self, heard: Callable[[], bytes]) -> None:
        # "partials": false skips the running transcript, for slow CPUs (a Raspberry Pi) where a
        # partial would hold up the final transcription.
        if self.config.get("partials") is False:
            return
        if time.monotonic() - self.last_partial >= PARTIAL_EVERY_S and self.jobs.empty():
            self.last_partial = time.monotonic()
            try:
                self.jobs.put_nowait(("partial", self.sequence, heard()))
            except queue.Full:
                pass

    def _on_end(self, pcm: bytes | None) -> None:
        if pcm is None:
            self._publish({"type": "dropped", "feed": self.id, "sequence": self.sequence})
            return
        try:
            self.jobs.put_nowait(("final", self.sequence, pcm))
        except queue.Full:
            self._publish({"type": "dropped", "feed": self.id, "sequence": self.sequence,
                           "detail": "Transcription fell behind; this transmission was skipped."})

    def _work(self) -> None:
        while (job := self.jobs.get()) is not None:
            kind, sequence, pcm = job
            if kind == "partial":
                if not self.inference_lock.acquire(blocking=False):
                    continue
                try:
                    with tempfile.TemporaryDirectory() as temp:
                        path = Path(temp) / "partial.wav"
                        write_wav(path, pcm)
                        text = self.recognize(path, *self._prompt())["text"]
                    self._publish({"type": "partial", "feed": self.id, "sequence": sequence,
                                   "heard_s": round(len(pcm) / 2 / RATE, 2), "text": text})
                except (OSError, RuntimeError, ValueError):
                    pass
                finally:
                    self.inference_lock.release()
                continue
            try:
                result = self.transcribe(pcm)
            except (OSError, RuntimeError, ValueError):
                self._publish({"type": "dropped", "feed": self.id, "sequence": sequence,
                               "detail": "This transmission could not be transcribed."})
                continue
            self._publish({"type": "final", "feed": self.id, "sequence": sequence, "origin": self.config["kind"],
                           "result": result})

    def transcribe(self, pcm: bytes) -> dict:
        """Save the clip, transcribe it, explain it, and keep the raw output with the record."""
        started = datetime.now(timezone.utc)
        run_id = uuid.uuid4().hex
        folder = self.run_root / started.strftime("%Y-%m-%d")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        audio = folder / f"{run_id}.wav"
        write_wav(audio, pcm)
        with self.inference_lock:
            began = time.perf_counter()
            prompt = self._prompt()
            # Hard stop for loops: ATC speech runs about 6 tokens a second, so a clip may not produce
            # more than 10 a second (plus a margin). A loop is cut instead of filling 224 tokens.
            decoding = {**LIVE_DECODING, "sample_len": min(224, int(10 * len(pcm) / 2 / RATE) + 16)}
            raw = self.recognize(audio, prompt[0] if prompt else None, decoding)
            asr_seconds = round(time.perf_counter() - began, 3)
        began = time.perf_counter()
        text = raw["text"]
        phraseology = self.config["phraseology"]
        speaker_turns = []
        for start, end in turns(text, phraseology):
            piece = text[start:end].strip()
            lead = start + (len(text[start:end]) - len(text[start:end].lstrip()))
            heading = self._match_nearby(self._from_context(piece, direction(understand(piece, "unknown", phraseology))))
            role = heading["speaker"]
            reading = combine(explain(piece, role, [], phraseology), understand(piece, role, phraseology), role)
            speaker_turns.append({
                "span": [lead, lead + len(piece)], "text": piece, "readable": readable(piece, reading["understanding"]),
                "direction": heading, "status": reading["status"], "explanation": reading["explanation"],
                "reason": reading["reason"], "understanding": reading["understanding"],
            })
        # The whole clip keeps its single-transmission reading for compatibility; turns are what the page shows.
        first = speaker_turns[0]
        role = first["direction"]["speaker"] if len(speaker_turns) == 1 else "unknown"
        analysis = explain(text, role, raw.get("segments", []), phraseology)
        analysis = combine(analysis, understand(text, role, phraseology), role)
        analysis["direction"] = first["direction"] if len(speaker_turns) == 1 else \
            {**first["direction"], "speaker": "unknown"}
        analysis["turns"] = speaker_turns
        result = {
            "pipeline_revision": "live-demo-v1", "run_id": run_id, "created_at": started.isoformat(),
            "output_origin": self.config["kind"], "feed": {k: self.config.get(k) for k in ("id", "name", "airport", "credit")},
            "audio_sha256": sha256_file(audio), "duration_s": round(len(pcm) / 2 / RATE, 2),
            "speaker_role": role, "role_source": "phrasing_rule_unverified",
            "transcript_raw": raw["text"], "model": getattr(self.recognize, "model", DEMO_MODEL),
            "model_revision": getattr(self.recognize, "revision", DEMO_REVISION),
            "decoding": {**decoding, "temperature": list(decoding["temperature"]),
                         "initial_prompt": prompt[0] if prompt else None},
            "asr_backend": raw.get("backend", "local"),
            "timings_s": {"transcription": asr_seconds, "explanation": round(time.perf_counter() - began, 3)},
            **analysis,
        }
        record = folder / f"{run_id}.json"
        record.write_text(json.dumps({**result, "raw_asr": _plain(raw)}, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
        record.chmod(0o600)
        audio.chmod(0o600)
        return result

    def _prompt(self) -> tuple:
        """Whisper context for feeds that opt in: fixed station and runway names only.

        Nearby callsigns are deliberately not included: on JFK audio Whisper recombined
        them into callsigns nobody said. They are matched after transcription instead.
        """
        return (self.config["prompt"],) if self.config.get("prompt") else ()

    SHORT_CALLSIGN_OPEN = re.compile(r"^\W*(?:(?:kennedy |new york )?(?:tower|ground|approach|departure)\W+)?(\d{1,4})(?: (?:heavy|super))?(?=\s*,)", re.I)
    # At the end only after a comma ("..., 24 heavy."), so "runway 22 left" or "level 700." never count.
    SHORT_CALLSIGN_CLOSE = re.compile(r",\s*(\d{1,4})(?: (?:heavy|super))?\W*$", re.I)
    CONTEXT_S = 300

    def _from_context(self, piece: str, heading: dict) -> dict:
        """Resolve a shortened callsign ("24 heavy", "1536") against one heard in full recently.

        Pilots and controllers drop the airline after first contact. When exactly one full callsign
        with the same number was heard on this feed in the last 5 minutes, the turn is attributed to
        it and marked from_context. Otherwise nothing is filled in. The transcript is not changed.
        """
        now = time.monotonic()
        recent = getattr(self, "recent_callsigns", {})
        self.recent_callsigns = {k: v for k, v in recent.items() if now - v["at"] < self.CONTEXT_S}
        if heading.get("aircraft"):
            number = re.sub(r"\D", "", heading["aircraft"])
            if number:
                self.recent_callsigns[heading["aircraft"]] = {"number": number, "written": heading["aircraft_written"], "at": now}
            return {**heading, "from_context": False}
        opened = self.SHORT_CALLSIGN_OPEN.match(piece)
        closed = None if opened else self.SHORT_CALLSIGN_CLOSE.search(piece)
        found = opened or closed
        if not found:
            return {**heading, "from_context": False}
        matches = [(designator, v) for designator, v in self.recent_callsigns.items() if v["number"] == found[1]]
        if len(matches) != 1:
            return {**heading, "from_context": False}
        designator, seen = matches[0]
        station_first = bool(re.match(r"^\W*(?:kennedy |new york )?(?:tower|ground|approach|departure)\b", piece, re.I))
        speaker = "pilot" if station_first or closed else "controller"
        return {**heading, "speaker": speaker, "aircraft": designator, "aircraft_written": seen["written"],
                "from_context": True}

    def _match_nearby(self, heading: dict) -> dict:
        """Compare the heard callsign with aircraft OpenSky reports near the feed. Never replaces it."""
        heard = heading.get("aircraft")
        nearby = sorted({c.strip().upper() for c in (self.context() if self.context else []) if c and c.strip()})
        if not heard or not nearby:
            return {**heading, "on_map": None, "possible": []}
        if heard in nearby:
            return {**heading, "on_map": heard, "possible": []}
        airline, number = heard[:3], heard[3:]
        possible = [c for c in nearby if c[:3] == airline and len(c) == len(heard)
                    and sum(a != b for a, b in zip(c[3:], number)) == 1]
        return {**heading, "on_map": None, "possible": possible[:3]}

    def clip(self, day: str, run_id: str) -> Path | None:
        if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) and re.fullmatch(r"[0-9a-f]{32}", run_id)):
            return None
        path = self.run_root / day / f"{run_id}.wav"
        return path if path.is_file() else None


def _plain(value):
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value
