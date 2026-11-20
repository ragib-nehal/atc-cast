const field = (id) => document.getElementById(id);
const audio = field("audio");
const canvas = field("waveform");
const select = field("clip");
const processButton = field("process");
const clips = new Map();
let waveform = null;
let waveformRequest = null;
let processing = false;

function message(text, error = false) {
  field("message").textContent = text;
  field("message").classList.toggle("error", error);
}

function drawWaveform() {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  const scale = window.devicePixelRatio || 1;
  canvas.width = width * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const center = height / 2;
  ctx.fillStyle = "#36535a";
  ctx.fillRect(0, center, width, 1);
  if (!waveform) return;
  const progress = Number.isFinite(audio.duration) ? audio.currentTime / audio.duration : 0;
  const step = width / waveform.length;
  waveform.forEach((peak, index) => {
    const bar = Math.max(2, Math.sqrt(peak) * (height - 7));
    ctx.fillStyle = index / waveform.length <= progress ? "#c3ffe9" : "#69b7a7";
    ctx.fillRect(index * step, center - bar / 2, Math.max(1, step - 2), bar);
  });
}

async function readWaveform(url) {
  waveformRequest?.abort();
  const controller = new AbortController();
  waveformRequest = controller;
  waveform = null;
  drawWaveform();
  let context;
  try {
    const response = await fetch(url, { signal: controller.signal });
    if (!response.ok) return;
    context = new AudioContext();
    const decoded = await context.decodeAudioData(await response.arrayBuffer());
    if (controller.signal.aborted) return;
    const pcm = decoded.getChannelData(0);
    waveform = Array.from({ length: 87 }, (_, i) => {
      const lo = Math.floor(i * pcm.length / 87);
      const hi = Math.floor((i + 1) * pcm.length / 87);
      let peak = 0;
      for (let j = lo; j < hi; j += 1) peak = Math.max(peak, Math.abs(pcm[j]));
      return peak;
    });
    drawWaveform();
  } catch {
    // Playback still works when waveform decoding is unavailable.
  } finally {
    if (context) await context.close().catch(() => {});
  }
}

function showClip() {
  const clip = clips.get(select.value);
  if (!clip) return;
  field("duration").textContent = `${clip.duration_s.toFixed(1)} s`;
  field("source").textContent = clip.source_id === "uwb_atcc" ? "UWB-ATCC" : clip.source_id;
  const role = clip.speaker_role.replace(/^./, (letter) => letter.toUpperCase());
  field("role").textContent = clip.role_source === "curated" ? `${role} · source label` : role;
  const url = "/audio/" + encodeURIComponent(clip.clip_id);
  audio.src = url;
  readWaveform(url);
  field("results").hidden = true;
  field("status").hidden = true;
  field("placeholder").hidden = false;
  message("");
  processButton.disabled = false;
}

function showResult(result) {
  const status = field("status");
  status.className = "status " + result.status;
  status.textContent = { explained: "Explained", uncertain: "Uncertain", unsupported: "Unsupported" }[result.status];
  status.hidden = false;
  field("transcript").textContent = result.transcript_raw.trim() || "No speech transcribed.";
  field("provenance").textContent = `Fresh local transcription · ${result.model.split("/").at(-1)} · ${result.timings_s.transcription.toFixed(1)} s`;
  field("explanation").textContent = result.explanation ?? result.reason;
  field("fields").hidden = !result.callsign;
  if (result.callsign) {
    field("callsign").textContent = result.callsign.raw;
    field("instruction").textContent = result.commands.map((command) => {
      if (command.unit === "degrees") return `${String(command.value).padStart(3, "0")}° heading`;
      if (command.unit === "flight_level") return `Flight level ${String(command.value).padStart(2, "0")}`;
      return `${command.value.toLocaleString("en-US")} feet`;
    }).join(", ");
  }
  const definitions = field("definitions");
  definitions.replaceChildren();
  for (const entry of result.glossary) {
    const paragraph = document.createElement("p");
    const label = document.createElement("strong");
    label.textContent = entry.term + ". ";
    const source = document.createElement("a");
    source.href = entry.source;
    source.textContent = "Source";
    source.target = "_blank";
    source.rel = "noopener noreferrer";
    paragraph.append(label, entry.definition + " ", source);
    definitions.append(paragraph);
  }
  field("glossary").hidden = !result.glossary.length;
  field("glossary").open = false;
  field("placeholder").hidden = true;
  field("results").hidden = false;
}

processButton.addEventListener("click", async () => {
  if (processing || !select.value) return;
  processing = true;
  select.disabled = processButton.disabled = true;
  processButton.textContent = "Transcribing locally…";
  message("Preparing the transcript and checking the instruction.");
  try {
    const response = await fetch(`/api/clips/${encodeURIComponent(select.value)}/process`, { method: "POST" });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    showResult(result);
    message("");
  } catch (error) {
    message(error.message || "Processing failed. Try again.", true);
  } finally {
    processButton.textContent = "Transcribe and explain";
    select.disabled = processButton.disabled = false;
    processing = false;
  }
});

select.addEventListener("change", showClip);
audio.addEventListener("timeupdate", drawWaveform);
audio.addEventListener("error", () => message("The recording could not be loaded.", true));
new ResizeObserver(drawWaveform).observe(canvas);

async function init() {
  try {
    const response = await fetch("/api/clips");
    if (!response.ok) throw new Error("The recording list could not be loaded.");
    const records = await response.json();
    select.replaceChildren();
    records.forEach((clip, index) => {
      clips.set(clip.clip_id, clip);
      const option = document.createElement("option");
      option.value = clip.clip_id;
      option.textContent = `Clip ${index + 1} · ${clip.duration_s.toFixed(1)} seconds`;
      select.append(option);
    });
    select.disabled = false;
    showClip();
  } catch (error) {
    message(error.message || "The recording list could not be loaded.", true);
  }
}

init();
