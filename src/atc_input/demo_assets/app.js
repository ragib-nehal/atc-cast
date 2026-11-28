// Recordings view (listening first) and the switch between Live and Recordings.
import { createMap, loadWorld, mapControls, reducedMotion } from "./map.js";
import { NEXT_STEP, STATUS_LABEL, el, explanationNodes, fillState, fillTranscript } from "./result.js";
import { startLive, showLive, hideLive } from "./live.js";

const $ = (id) => document.getElementById(id);
const audio = $("audio");
const canvas = $("waveform");
const scrub = $("scrub");
const playButton = $("play");
const processButton = $("process");
const mapFigure = $("map");
const listToggle = $("browse-toggle");
const clipList = $("clip-list");
const phone = matchMedia("(max-width: 760px)");
const PROCESS_ERROR = "Could not process this recording. Check the model and audio files, then retry.";

const state = {
  clips: [],
  selected: null,
  results: new Map(),
  played: new Set(),
  peaks: new Map(),
  processing: null,
  map: null,
};

const placeOf = (clip) => clip.context.split(";")[0].trim();
const sourceName = (clip) => (clip.source_id === "uwb_atcc" ? "UWB-ATCC" : clip.source_id);
const seconds = (value) => (Number.isFinite(value) ? value : 0).toFixed(1);
const clipName = (clip) => `Recording ${state.clips.indexOf(clip) + 1}`;
const selectedClip = () => state.clips.find((clip) => clip.clip_id === state.selected);
const upper = (text) => text.replace(/^./, (c) => c.toUpperCase());

/* ---------- Modes ---------- */

function setMode(mode) {
  for (const button of document.querySelectorAll(".mode")) {
    button.setAttribute("aria-current", String(button.dataset.mode === mode));
  }
  $("recordings-view").hidden = mode !== "recordings";
  $("live-view").hidden = mode !== "live";
  if (mode === "live") {
    audio.pause();
    showLive();
  } else {
    hideLive();
  }
  if (location.hash !== `#${mode}`) history.replaceState(null, "", `#${mode}`);
}

for (const button of document.querySelectorAll(".mode")) {
  button.addEventListener("click", () => setMode(button.dataset.mode));
}

/* ---------- Recordings list ---------- */

function renderList() {
  clipList.replaceChildren();
  for (const clip of state.clips) {
    const button = el("button", "clip");
    button.type = "button";
    const result = state.results.get(clip.clip_id);
    button.append(
      el("span", "clip-dot"),
      el("span", "clip-name", clipName(clip)),
      el("span", "clip-length", `${seconds(clip.duration_s)} s`),
      el("span", "clip-sub", placeOf(clip)),
    );
    if (result) button.append(el("span", `clip-result ${result.status}`, STATUS_LABEL[result.status]));
    if (clip.clip_id === state.selected) button.setAttribute("aria-current", "true");
    button.addEventListener("click", () => {
      select(clip.clip_id);
      if (phone.matches) {
        setListOpen(false);
        playButton.focus();
      }
    });
    const item = el("li");
    item.append(button);
    clipList.append(item);
  }
}

function setListOpen(open) {
  clipList.classList.toggle("open", open);
  listToggle.setAttribute("aria-expanded", String(open));
  listToggle.textContent = open ? "Hide recordings" : "Change recording";
}

listToggle.addEventListener("click", () => setListOpen(listToggle.getAttribute("aria-expanded") !== "true"));

/* ---------- Selection ---------- */

function select(clipId) {
  if (state.selected === clipId) return;
  state.selected = clipId;
  const clip = selectedClip();
  audio.pause();
  audio.removeAttribute("src");
  audio.load();
  $("audio-notice").hidden = true;
  $("clip-title").textContent = clipName(clip);
  $("clip-meta").replaceChildren(el("span", "place", placeOf(clip)),
    `. ${upper(clip.speaker_role)}, as labeled in the dataset.`);
  $("total").textContent = seconds(clip.duration_s);
  $("elapsed").textContent = seconds(0);
  setPlayState("idle");
  playButton.disabled = true;
  audio.src = `/audio/${encodeURIComponent(clip.clip_id)}`;
  loadPeaks(clip.clip_id, audio.src);
  updateScrub();
  renderList();
  state.map?.markRegion(placeOf(clip));
  if (state.map?.zoomed() && state.map.hasRegion(placeOf(clip))) state.map.zoomTo(placeOf(clip));
  renderRun();
  const result = state.results.get(clip.clip_id);
  if (result) renderResult(result);
  else $("result").hidden = true;
}

/* ---------- Player ---------- */

function setPlayState(mode) {
  playButton.dataset.state = mode;
  $("play-label").textContent = { idle: "Play recording", playing: "Pause", paused: "Resume", ended: "Play again" }[mode];
  mapFigure.classList.toggle("on-air", mode === "playing");
}

playButton.addEventListener("click", () => {
  if (!audio.paused) {
    audio.pause();
    return;
  }
  const clip = selectedClip();
  // The map answers "where is this from?" as the recording starts.
  if (state.map && !state.map.zoomed() && state.map.hasRegion(placeOf(clip))) state.map.zoomTo(placeOf(clip));
  audio.play().catch(() => showAudioError());
});

function showAudioError() {
  const notice = $("audio-notice");
  notice.textContent = "This recording could not be loaded. Choose another recording, or restart the demo.";
  notice.hidden = false;
  playButton.disabled = true;
  setPlayState("idle");
}

audio.addEventListener("loadedmetadata", () => {
  playButton.disabled = false;
  scrub.tabIndex = 0;
  scrub.setAttribute("aria-disabled", "false");
  $("total").textContent = seconds(audio.duration);
  updateScrub();
});
audio.addEventListener("play", () => {
  setPlayState("playing");
  tick();
});
audio.addEventListener("pause", () => {
  if (!audio.ended) setPlayState(audio.currentTime > 0 ? "paused" : "idle");
  updateScrub();
});
audio.addEventListener("ended", () => {
  setPlayState("ended");
  state.played.add(state.selected);
  renderRun();
  updateScrub();
});
audio.addEventListener("seeked", updateScrub);
audio.addEventListener("error", () => {
  if (audio.getAttribute("src")) showAudioError();
});

function tick() {
  updateScrub();
  if (!audio.paused) requestAnimationFrame(tick);
}

function updateScrub() {
  const duration = Number.isFinite(audio.duration) ? audio.duration : selectedClip()?.duration_s || 0;
  const current = audio.currentTime || 0;
  $("elapsed").textContent = seconds(current);
  scrub.setAttribute("aria-valuemax", seconds(duration));
  scrub.setAttribute("aria-valuenow", seconds(current));
  scrub.setAttribute("aria-valuetext", `${seconds(current)} of ${seconds(duration)} seconds`);
  drawWaveform(duration ? current / duration : 0);
}

function seekTo(time) {
  if (!Number.isFinite(audio.duration)) return;
  audio.currentTime = Math.min(audio.duration, Math.max(0, time));
  if (playButton.dataset.state === "ended") setPlayState("paused");
  updateScrub();
}

scrub.addEventListener("pointerdown", (event) => {
  if (scrub.getAttribute("aria-disabled") === "true") return;
  scrub.setPointerCapture(event.pointerId);
  const seek = (e) => {
    const box = scrub.getBoundingClientRect();
    seekTo(((e.clientX - box.left) / box.width) * audio.duration);
  };
  seek(event);
  scrub.onpointermove = seek;
});
scrub.addEventListener("pointerup", () => { scrub.onpointermove = null; });
scrub.addEventListener("keydown", (event) => {
  const moves = { ArrowLeft: -0.5, ArrowDown: -0.5, ArrowRight: 0.5, ArrowUp: 0.5, PageDown: -1, PageUp: 1 };
  if (event.key in moves) seekTo(audio.currentTime + moves[event.key]);
  else if (event.key === "Home") seekTo(0);
  else if (event.key === "End") seekTo(audio.duration);
  else return;
  event.preventDefault();
});

async function loadPeaks(clipId, url) {
  if (state.peaks.has(clipId)) return;
  let context;
  try {
    const response = await fetch(url);
    if (!response.ok) return;
    context = new AudioContext();
    const decoded = await context.decodeAudioData(await response.arrayBuffer());
    const pcm = decoded.getChannelData(0);
    const bars = 96;
    const peaks = Array.from({ length: bars }, (_, i) => {
      let peak = 0;
      const end = Math.floor(((i + 1) * pcm.length) / bars);
      for (let j = Math.floor((i * pcm.length) / bars); j < end; j += 1) peak = Math.max(peak, Math.abs(pcm[j]));
      return peak;
    });
    const loudest = Math.max(...peaks, 1e-6);
    state.peaks.set(clipId, peaks.map((p) => p / loudest));
    if (state.selected === clipId) updateScrub();
  } catch {
    // The player still works without a drawn waveform.
  } finally {
    if (context) context.close().catch(() => {});
  }
}

function drawWaveform(progress) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = window.devicePixelRatio || 1;
  if (canvas.width !== Math.round(width * ratio)) canvas.width = Math.round(width * ratio);
  if (canvas.height !== Math.round(height * ratio)) canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);
  const styles = getComputedStyle(document.documentElement);
  const played = styles.getPropertyValue("--signal").trim();
  const rest = styles.getPropertyValue("--coast").trim();
  const ink = styles.getPropertyValue("--ink").trim();
  const peaks = state.peaks.get(state.selected);
  const middle = height / 2;
  if (!peaks) {
    ctx.fillStyle = rest;
    ctx.fillRect(0, middle - 1, width, 2);
  } else {
    const step = width / peaks.length;
    peaks.forEach((peak, index) => {
      const bar = Math.max(2, Math.sqrt(peak) * (height - 6));
      ctx.fillStyle = (index + 0.5) / peaks.length <= progress ? played : rest;
      ctx.fillRect(index * step, middle - bar / 2, Math.max(1, step - 1.5), bar);
    });
  }
  if (progress > 0) {
    ctx.fillStyle = ink;
    ctx.fillRect(Math.min(width - 2, progress * width), 0, 2, height);
  }
}

new ResizeObserver(() => updateScrub()).observe(canvas);

/* ---------- Transcribe and explain ---------- */

function renderRun(errorText) {
  const id = state.selected;
  const busy = state.processing !== null;
  const status = $("run-status");
  processButton.disabled = busy || !id;
  processButton.classList.toggle("primary", state.played.has(id) && !state.results.has(id));
  processButton.textContent = state.processing === id ? "Transcribing…"
    : errorText ? "Try again"
    : state.results.has(id) ? "Transcribe again" : "Transcribe and explain";
  status.classList.toggle("error", Boolean(errorText));
  status.classList.toggle("working", state.processing === id);
  if (errorText) status.textContent = errorText;
  else if (state.processing === id) status.textContent = "Transcribing on this computer. This can take a few seconds.";
  else if (busy) status.textContent = "Another recording is being transcribed.";
  else status.textContent = "";
}

processButton.addEventListener("click", async () => {
  const id = state.selected;
  if (!id || state.processing) return;
  state.processing = id;
  renderRun();
  let errorText = "";
  try {
    const response = await fetch(`/api/clips/${encodeURIComponent(id)}/process`, { method: "POST" });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error || PROCESS_ERROR);
    state.results.set(id, body);
  } catch (error) {
    errorText = error instanceof TypeError ? PROCESS_ERROR : error.message || PROCESS_ERROR;
  } finally {
    state.processing = null;
  }
  renderList();
  if (state.selected !== id) {
    renderRun();
    return;
  }
  renderRun(errorText);
  if (!errorText) {
    renderResult(state.results.get(id));
    $("result-state").focus({ preventScroll: true });
    if (phone.matches) $("result").scrollIntoView({ behavior: reducedMotion.matches ? "auto" : "smooth", block: "start" });
  }
});

/* ---------- Result ---------- */

function renderResult(result) {
  $("result").hidden = false;
  const stateLine = fillState($("result-state"), result.status);
  stateLine.tabIndex = -1;
  const transcript = $("transcript");
  delete transcript.dataset.focus;
  const nodes = explanationNodes(result, tokenButton);
  $("statement").replaceChildren(...nodes);
  $("next-step").textContent = NEXT_STEP[result.status];
  fillTranscript(transcript, result);
  const tokens = [...$("statement").querySelectorAll(".token")].map((node) => node.textContent);
  $("evidence-hint").textContent = tokens.length
    ? `Select ${tokens.join(" or ")} above to highlight the words in the transcript.`
    : result.transcript_raw.trim() ? "No words in this transcript were matched to a supported instruction." : "";

  const definitions = $("definitions");
  definitions.replaceChildren();
  for (const entry of result.glossary) {
    const link = el("a", "", "Source");
    link.href = entry.source;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const dd = el("dd", "", `${entry.definition} `);
    dd.append(link);
    definitions.append(el("dt", "", entry.term), dd);
  }
  $("definitions-box").hidden = !result.glossary.length;
  $("definitions-box").open = false;
  $("provenance-box").open = false;
  renderProvenance(result);
}

function tokenButton(role, className) {
  const button = el("button", className);
  button.type = "button";
  button.dataset.role = role;
  button.setAttribute("aria-pressed", "false");
  button.setAttribute("aria-controls", "transcript");
  button.addEventListener("click", () => {
    const transcript = $("transcript");
    const on = button.getAttribute("aria-pressed") !== "true";
    for (const other of $("statement").querySelectorAll(".token")) other.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-pressed", String(on));
    if (on) transcript.dataset.focus = role;
    else delete transcript.dataset.focus;
    const box = transcript.getBoundingClientRect();
    if (on && (box.bottom > innerHeight || box.top < 0)) {
      transcript.scrollIntoView({ behavior: reducedMotion.matches ? "auto" : "smooth", block: "center" });
    }
  });
  return button;
}

function renderProvenance(result) {
  const clip = result.clip;
  const rows = [
    ["Transcript", result.output_origin === "fresh" ? "New machine transcription, made on this computer" : result.output_origin],
    ["Speech model", result.model, true],
    ["Model revision", result.model_revision, true],
    ["Transcription time", `${result.timings_s.transcription.toFixed(1)} s`],
    ["Speaker role", clip.role_source === "curated" ? `${upper(clip.speaker_role)}, from the dataset label (not predicted)` : upper(clip.speaker_role)],
    ["Recording source", `${sourceName(clip)}, manifest ${clip.manifest_version}`],
    ["Clip", clip.clip_id, true],
    ["Audio SHA-256", result.audio_sha256, true],
    ["Run", result.run_id, true],
    ["Pipeline", result.pipeline_revision, true],
  ];
  const list = $("provenance");
  list.replaceChildren();
  for (const [term, value, mono] of rows) list.append(el("dt", "", term), el("dd", mono ? "mono" : "", value));
}

/* ---------- Start ---------- */

async function init() {
  let world = null;
  const worldPromise = loadWorld().then((data) => { world = data; }).catch(() => {});
  try {
    const response = await fetch("/api/clips");
    if (!response.ok) throw new Error();
    state.clips = await response.json();
    if (!state.clips.length) throw new Error();
  } catch {
    $("clip-title").textContent = "Recordings unavailable";
    $("clip-meta").textContent = "The recording list could not be loaded. Restart the demo, then reload this page.";
    setMode("recordings");
    return;
  }
  await worldPromise;
  const counts = new Map();
  for (const clip of state.clips) counts.set(placeOf(clip), (counts.get(placeOf(clip)) || 0) + 1);
  if (world) {
    state.map = createMap({
      figure: mapFigure, svg: $("map-svg"), world, regions: counts,
      onRegion: (place) => {
        const clip = selectedClip();
        if (!clip || placeOf(clip) !== place) select(state.clips.find((item) => placeOf(item) === place).clip_id);
        if (phone.matches) setListOpen(true);
      },
    });
    mapControls(state.map, mapFigure);
  } else {
    mapFigure.hidden = true;
  }
  $("browse-title").textContent = `Recordings (${state.clips.length})`;
  select(state.clips[0].clip_id);
  startLive({ clips: state.clips, world, counts, placeOf, clipName: (id) => clipName(state.clips.find((c) => c.clip_id === id)) });
  setMode(location.hash === "#recordings" ? "recordings" : "live");
}

init();
