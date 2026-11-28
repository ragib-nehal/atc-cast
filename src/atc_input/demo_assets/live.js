// Live view: one channel at a time (a live feed, or the simulated replay of approved
// recordings), transcribed on this computer, plus optional OpenSky aircraft positions.
import { createMap, mapControls, reducedMotion, svgEl } from "./map.js";
import { el, explanationNodes, fillState, fillTranscript, normalizeCallsign } from "./result.js";

const $ = (id) => document.getElementById(id);
const audio = $("live-audio");
const replay = new Audio();
const figure = $("sky");
const listenButton = $("listen");
const log = [];
const planes = new Map();
const PLANE = "M0-10L1.6-3.2L9-.5V1.6L1.6.4L1.2 6L4 8V9.4L0 8.4L-4 9.4V8L-1.2 6L-1.6.4L-9 1.6V-.5L-1.6-3.2Z";
const AIRCRAFT_MAX_WIDTH = 400;
const MAX_ESTIMATE_S = 45;
const STALE_S = 60;
// Map units across the view when following a region polygon (Czechia is ~16 wide).
const FOCUS_WIDTH = 22;

let ctx = null;
let map = null;
let layer = null;
let feedLayer = null;
let source = null;
let listening = false;
let visible = false;
let pollTimer = 0;
let feed = { status: "waiting", aircraft: [] };
let selectedPlane = null;
let current = null;
let meter = null;
let feeds = [];
let channel = null;

// Both real feeds and stand-ins stream through the live engine; only "live" is real radio.
const isLive = () => channel?.kind === "live" || channel?.kind === "standin";

export async function startLive(context) {
  ctx = context;
  if (context.world) {
    map = createMap({ figure, svg: $("sky-svg"), world: context.world, regions: context.counts, regionFocusWidth: FOCUS_WIDTH });
    mapControls(map, figure);
    feedLayer = svgEl("g", { class: "feed-airports" });
    layer = svgEl("g", { class: "aircraft-layer" });
    map.overlay.append(feedLayer, layer);
    routeLayer();
    map.svg.addEventListener("click", (event) => {
      const node = event.target.closest(".aircraft");
      selectPlane(node ? node.dataset.icao : null);
    });
    requestAnimationFrame(frame);
  } else {
    figure.hidden = true;
  }
  try {
    feeds = await (await fetch("/api/live/feeds")).json();
  } catch {
    feeds = [{ id: "simulated", kind: "simulated", name: "Simulated: approved recordings", region: null, airports: [] }];
  }
  const picker = $("feed-pick");
  picker.replaceChildren(...feeds.map((item) => {
    const option = el("option", "", item.name);
    option.value = item.id;
    return option;
  }));
  picker.disabled = feeds.length < 2;
  // Prefer a real feed when one is configured.
  chooseFeed((feeds.find((item) => item.kind === "live") || feeds.find((item) => item.kind === "standin") || feeds[0]).id,
             { initial: true });
}

$("feed-pick").addEventListener("change", (event) => chooseFeed(event.target.value));

function chooseFeed(id, { initial = false } = {}) {
  const wasListening = listening;
  if (listening) stopListening();
  channel = feeds.find((item) => item.id === id);
  $("feed-pick").value = id;
  $("live-title").textContent = channel.airport ? `${channel.name}` : channel.region || channel.name;
  const roleRule = "The speaker is treated as the controller only when a transmission opens with a callsign. This rule is not verified.";
  $("sim-note").textContent = channel.kind === "live"
    ? `Live audio from ${channel.credit}. Transmissions are detected and transcribed on this computer. ${roleRule}`
    : channel.kind === "standin"
      ? `Stand-in feed. Approved recordings stream in real time through the live engine. This is not a radio feed. ${roleRule}`
    : channel.kind === "simulated"
      ? "Simulated live. Approved recordings are replayed on a timeline and transcribed on this computer as they play. This is not a radio feed."
      : channel.name;
  $("feed-credit").textContent = channel.kind === "live" ? `Audio: ${channel.credit}, used with permission` : "";
  for (const plane of planes.values()) plane.node.remove();
  planes.clear();
  selectPlane(null);
  placeFeedAirports();
  map?.markRegion(channel.region);
  if (!initial) focusChannel();
  if (visible) poll();
  if (wasListening) startListening();
}

function focusChannel() {
  if (!map || !channel) return;
  if (channel.region && map.hasRegion(channel.region)) {
    map.zoomTo(channel.region, FOCUS_WIDTH);
  } else if (channel.box) {
    const [south, west, north, east] = channel.box;
    const [x0, y0] = map.project(west, north), [x1, y1] = map.project(east, south);
    map.fitBox([Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)], 0.05);
  }
}

function placeFeedAirports() {
  if (!feedLayer) return;
  feedLayer.replaceChildren();
  for (const airport of channel.airports || []) {
    if (airport.latitude == null) continue;
    const group = svgEl("g", { class: "airport feed" });
    group.dataset.lon = airport.longitude;
    group.dataset.lat = airport.latitude;
    const label = svgEl("text", { x: 9, y: 4 });
    label.textContent = airport.code;
    group.append(svgEl("circle", { r: 5 }), label);
    feedLayer.append(group);
  }
}

export function showLive() {
  visible = true;
  poll();
}

export function hideLive() {
  visible = false;
  clearTimeout(pollTimer);
  if (listening) stopListening();
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(pollTimer);
  else if (visible) poll();
});

/* ---------- Channel ---------- */

listenButton.addEventListener("click", () => (listening ? stopListening() : startListening()));

function startListening() {
  if (!channel) return;
  listening = true;
  listenButton.dataset.state = "playing";
  $("listen-label").textContent = "Stop listening";
  setAir("quiet");
  setNow(isLive() ? "Connecting to the feed…" : "Waiting for the next transmission.", "");
  ensureMeter();
  if (isLive()) {
    audio.onloadedmetadata = audio.onended = null;
    audio.src = `/api/live/feeds/${encodeURIComponent(channel.id)}/audio`;
    audio.play().catch(() => setNow("Your browser blocked playback. Press Stop listening, then Listen live.", ""));
  }
  source = new EventSource(`/api/live/events?feed=${encodeURIComponent(channel.id)}`);
  source.addEventListener("status", (event) => onStatus(JSON.parse(event.data)));
  source.addEventListener("start", (event) => onStart(JSON.parse(event.data)));
  source.addEventListener("partial", (event) => onPartial(JSON.parse(event.data)));
  source.addEventListener("final", (event) => onFinal(JSON.parse(event.data)));
  source.addEventListener("dropped", (event) => onDropped(JSON.parse(event.data)));
  source.addEventListener("error", (event) => {
    if (event.data) {
      setNow(JSON.parse(event.data).error, "");
      setAir("quiet");
    } else if (source.readyState === EventSource.CLOSED) {
      stopListening("The channel could not be reached. Check that the demo is running, then press Listen live.");
    }
  });
  if (map && !map.zoomed()) focusChannel();
}

function stopListening(message = "Press Listen live to hear the channel and watch the transcript form.") {
  listening = false;
  source?.close();
  source = null;
  audio.pause();
  audio.removeAttribute("src");
  audio.load();
  current = null;
  listenButton.dataset.state = "idle";
  $("listen-label").textContent = "Listen live";
  setAir("off");
  setNow(message, "");
}

function setAir(mode) {
  const pill = $("on-air");
  pill.dataset.state = mode;
  pill.textContent = { off: "Not listening", quiet: "Quiet", on: "On air", checking: "Transcribing", connecting: "Connecting" }[mode];
  figure.classList.toggle("on-air", mode === "on");
}

function setNow(label, text, partial = false) {
  $("live-label").textContent = label;
  const node = $("live-text");
  node.classList.toggle("partial", partial);
  node.hidden = !text;
  node.textContent = text;
  $("live-result").hidden = true;
}

const transmissionName = (event) => (event.clip_id ? `${ctx.clipName(event.clip_id)}, replayed` : "Transmission");

function onStatus(event) {
  if (!isLive()) return;
  const messages = {
    starting: ["connecting", "Connecting to the feed…"],
    on: ["quiet", "Connected. Waiting for the next transmission."],
    reconnecting: ["connecting", "The feed dropped. Reconnecting…"],
    error: ["off", "The feed could not be opened. Check the feed list and that ffmpeg is installed."],
    stopped: ["off", "The feed is stopped."],
  };
  const [air, text] = messages[event.state] || ["quiet", ""];
  if (!current) {
    setAir(air);
    setNow(text, "");
  }
}

function onStart(event) {
  current = event;
  setAir("on");
  setNow(`${transmissionName(event)}. Listening…`, "");
  if (isLive()) return; // The live audio is already playing from the feed.
  audio.src = `/audio/${encodeURIComponent(event.clip_id)}`;
  audio.onloadedmetadata = () => {
    const offset = Date.now() / 1000 - event.started_at;
    if (offset >= audio.duration) return;
    audio.currentTime = Math.max(0, offset);
    audio.play().catch(() => setNow("Your browser blocked playback. Press Stop listening, then Listen live.", ""));
  };
  audio.onended = () => {
    if (current?.sequence === event.sequence) {
      setAir("checking");
      $("live-label").textContent = "Transcribing the full transmission…";
    }
  };
}

function onPartial(event) {
  if (current?.sequence !== event.sequence) return;
  setNow(`Partial machine transcript, ${event.heard_s.toFixed(1)} s heard`, event.text.trim() || "…", true);
}

function onDropped(event) {
  if (current?.sequence !== event.sequence) return;
  current = null;
  setAir("quiet");
  setNow(event.detail || "That was too short to be a transmission. Waiting for the next one.", "");
}

function onFinal(event) {
  const entry = { ...event, at: new Date(), feedName: channel?.name };
  log.unshift(entry);
  log.length = Math.min(log.length, 30);
  if (current?.sequence === event.sequence) {
    current = null;
    setAir("quiet");
    $("live-label").textContent = transmissionName(event);
    $("live-text").hidden = true;
    const box = $("live-result");
    box.replaceChildren(...resultNodes(event.result));
    box.hidden = false;
  }
  renderLog();
  if (selectedPlane) renderPlane();
}

function resultNodes(result) {
  const badge = fillState(el("p"), result.status);
  const statement = el("p", "live-statement");
  statement.append(...explanationNodes(result, (role, className) => el("span", `${className} static`)));
  const transcript = el("p", "transcript compact");
  fillTranscript(transcript, result);
  return [badge, statement, transcript];
}

function clipUrl(entry) {
  const result = entry.result;
  if (!["live", "standin"].includes(entry.origin) || !result.feed) return null;
  return `/api/live/clips/${encodeURIComponent(result.feed.id)}/${result.created_at.slice(0, 10)}/${result.run_id}.wav`;
}

function renderLog() {
  const list = $("live-log");
  list.replaceChildren();
  for (const entry of log) {
    const item = el("li", "log-item");
    const time = el("time", "log-time", entry.at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" }));
    time.dateTime = entry.at.toISOString();
    const head = el("p", "log-head");
    head.append(time, ` ${entry.clip_id ? transmissionName(entry) : entry.feedName || "Live feed"}`);
    const url = clipUrl(entry);
    if (url) {
      const button = el("button", "replay", "Replay");
      button.type = "button";
      button.setAttribute("aria-label", `Replay the transmission heard at ${time.textContent}`);
      button.addEventListener("click", () => {
        replay.src = url;
        replay.play().catch(() => {});
      });
      head.append(button);
    }
    item.append(head, ...resultNodes(entry.result));
    list.append(item);
  }
  $("log-empty").hidden = log.length > 0;
}

/* Level meter driven by the real audio signal. */
function ensureMeter() {
  if (meter) {
    meter.context.resume();
    return;
  }
  try {
    const context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 512;
    context.createMediaElementSource(audio).connect(analyser);
    analyser.connect(context.destination);
    meter = { context, analyser, data: new Uint8Array(analyser.fftSize), history: new Array(48).fill(0) };
  } catch {
    meter = null;
  }
}

function drawMeter() {
  const canvas = $("level");
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = devicePixelRatio || 1;
  if (canvas.width !== Math.round(width * ratio)) { canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio); }
  const g = canvas.getContext("2d");
  g.setTransform(ratio, 0, 0, ratio, 0, 0);
  g.clearRect(0, 0, width, height);
  if (!meter) return;
  let level = 0;
  if (!audio.paused) {
    meter.analyser.getByteTimeDomainData(meter.data);
    for (const value of meter.data) level = Math.max(level, Math.abs(value - 128) / 128);
  }
  meter.history.push(Math.min(1, level * 1.6));
  meter.history.shift();
  const styles = getComputedStyle(document.documentElement);
  g.fillStyle = styles.getPropertyValue(audio.paused ? "--coast" : "--signal").trim();
  const step = width / meter.history.length;
  meter.history.forEach((value, index) => {
    const bar = Math.max(2, value * (height - 2));
    g.fillRect(index * step, (height - bar) / 2, Math.max(1, step - 2), bar);
  });
}

/* ---------- Aircraft positions ---------- */

async function poll() {
  clearTimeout(pollTimer);
  if (!visible || document.hidden) return;
  try {
    const response = await fetch(`/api/aircraft${channel?.region ? `?region=${encodeURIComponent(channel.region)}` : ""}`);
    feed = await response.json();
  } catch {
    feed = { ...feed, status: "unavailable" };
  }
  applyFeed();
  if (feed.status !== "disabled") pollTimer = setTimeout(poll, Math.max(10, feed.poll_s || 30) * 1000);
}

function applyFeed() {
  const now = performance.now();
  const seen = new Set();
  for (const aircraft of feed.aircraft || []) {
    seen.add(aircraft.icao24);
    let plane = planes.get(aircraft.icao24);
    if (!plane) {
      plane = { node: makePlaneNode(aircraft.icao24), history: [], shown: null };
      planes.set(aircraft.icao24, plane);
      layer?.append(plane.node);
    }
    if (plane.data?.time_position !== aircraft.time_position) plane.history.push([aircraft.longitude, aircraft.latitude]);
    plane.history = plane.history.slice(-120);
    plane.from = plane.shown;
    plane.blendStart = now;
    plane.data = aircraft;
    plane.gone = false;
    plane.node.querySelector(".ac-label").textContent = aircraft.callsign || aircraft.icao24;
    plane.node.classList.toggle("ground", aircraft.on_ground);
  }
  if (feed.status === "ok") {
    for (const [icao, plane] of planes) {
      if (seen.has(icao)) continue;
      if (icao === selectedPlane) {
        plane.gone = true; // Keep the open flight; say it left the covered area.
        continue;
      }
      plane.node.remove();
      planes.delete(icao);
    }
  }
  renderPicker();
  renderStatus();
  if (selectedPlane) renderPlane();
}

function makePlaneNode(icao) {
  const group = svgEl("g", { class: "aircraft" });
  group.dataset.icao = icao;
  const turn = svgEl("g", { class: "ac-turn" });
  turn.append(svgEl("circle", { class: "ac-hit", r: 14 }), svgEl("path", { class: "ac-glyph", d: PLANE }));
  group.append(turn, svgEl("text", { class: "ac-label", x: 12, y: 4 }));
  return group;
}

/** Dead reckoning from the last reported position, speed, and track. Capped, never extended indefinitely. */
function estimate(data, nowSeconds) {
  const elapsed = Math.min(MAX_ESTIMATE_S, Math.max(0, nowSeconds - data.time_position));
  if (data.on_ground || data.velocity_ms == null || data.true_track_deg == null || reducedMotion.matches) {
    return [data.longitude, data.latitude];
  }
  const distance = data.velocity_ms * elapsed;
  const track = (data.true_track_deg * Math.PI) / 180;
  const lat = data.latitude + (distance * Math.cos(track)) / 111320;
  const lon = data.longitude + (distance * Math.sin(track)) / (111320 * Math.cos((data.latitude * Math.PI) / 180));
  return [lon, lat];
}

function frame(now) {
  requestAnimationFrame(frame);
  if (!visible) return;
  drawMeter();
  if (!map || !layer) return;
  const upp = map.unitsPerPixel();
  const crowd = map.view()[2] <= AIRCRAFT_MAX_WIDTH;
  layer.classList.toggle("only-selected", !crowd);
  const seconds = Date.now() / 1000;
  const showLabels = map.view()[2] < 12;
  for (const [icao, plane] of planes) {
    const target = map.project(...(plane.gone ? [plane.data.longitude, plane.data.latitude] : estimate(plane.data, seconds)));
    let point = target;
    if (plane.from && !reducedMotion.matches) {
      const t = Math.min(1, (now - plane.blendStart) / 1500);
      const k = 1 - Math.pow(1 - t, 3);
      point = [plane.from[0] + (target[0] - plane.from[0]) * k, plane.from[1] + (target[1] - plane.from[1]) * k];
      if (t >= 1) plane.from = null;
    }
    plane.shown = point;
    plane.node.setAttribute("transform", `translate(${point[0].toFixed(3)} ${point[1].toFixed(3)}) scale(${upp})`);
    plane.node.firstChild.setAttribute("transform", `rotate(${plane.data.true_track_deg ?? 0})`);
    plane.node.classList.toggle("stale", plane.gone || seconds - plane.data.last_contact > STALE_S);
    plane.node.classList.toggle("labeled", showLabels || icao === selectedPlane);
  }
  for (const node of feedLayer?.children || []) {
    const [x, y] = map.project(Number(node.dataset.lon), Number(node.dataset.lat));
    node.setAttribute("transform", `translate(${x.toFixed(3)} ${y.toFixed(3)}) scale(${upp})`);
  }
  drawRoute(upp);
}

/* ---------- One flight: route, profile, details ---------- */

const flights = new Map(); // icao24 -> { at, data }
let flightRequest = 0;
const route = { group: null };

function routeLayer() {
  if (!route.group) {
    route.group = svgEl("g", { class: "route-layer" });
    route.flown = svgEl("polyline", { class: "route-flown" });
    route.planned = svgEl("polyline", { class: "route-planned" });
    route.airports = svgEl("g", { class: "route-airports" });
    route.group.append(route.planned, route.flown, route.airports);
    map.overlay.insertBefore(route.group, layer);
  }
  return route;
}

const toRad = (d) => (d * Math.PI) / 180;
function distanceKm([lon1, lat1], [lon2, lat2]) {
  const a = Math.sin(toRad(lat2 - lat1) / 2) ** 2
    + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(toRad(lon2 - lon1) / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** Points along the great circle between two lon/lat positions. */
function greatCircle([lon1, lat1], [lon2, lat2], steps = 48) {
  const p1 = [toRad(lat1), toRad(lon1)], p2 = [toRad(lat2), toRad(lon2)];
  const d = distanceKm([lon1, lat1], [lon2, lat2]) / 6371;
  if (d < 1e-6) return [[lon1, lat1]];
  return Array.from({ length: steps + 1 }, (_, i) => {
    const f = i / steps;
    const A = Math.sin((1 - f) * d) / Math.sin(d), B = Math.sin(f * d) / Math.sin(d);
    const x = A * Math.cos(p1[0]) * Math.cos(p1[1]) + B * Math.cos(p2[0]) * Math.cos(p2[1]);
    const y = A * Math.cos(p1[0]) * Math.sin(p1[1]) + B * Math.cos(p2[0]) * Math.sin(p2[1]);
    const z = A * Math.sin(p1[0]) + B * Math.sin(p2[0]);
    return [(Math.atan2(y, x) * 180) / Math.PI, (Math.atan2(z, Math.hypot(x, y)) * 180) / Math.PI];
  });
}

const located = (airport) => airport && airport.latitude != null && airport.longitude != null;

function flightGeometry() {
  const plane = planes.get(selectedPlane);
  const flight = flights.get(selectedPlane)?.data;
  if (!plane || !flight) return null;
  const path = flight.track?.status === "ok" ? flight.track.path.map((p) => [p.longitude, p.latitude]) : [];
  const stops = (flight.reference?.route?.airports || []).filter(located);
  const destination = stops.at(-1);
  return { plane, flight, path, stops, destination };
}

function drawRoute(upp) {
  if (!route.group) return;
  const geometry = selectedPlane && flightGeometry();
  route.group.classList.toggle("hidden", !geometry);
  const plane = planes.get(selectedPlane);
  if (!plane?.shown) return;
  const here = plane.shown;
  const toPoints = (list) => list.map((p) => `${p[0].toFixed(2)},${p[1].toFixed(2)}`).join(" ");
  const flown = geometry?.path.length ? geometry.path.map((p) => map.project(...p)) : plane.history.map((p) => map.project(...p));
  route.flown.setAttribute("points", toPoints([...flown, here]));
  route.group.classList.remove("hidden");
  if (geometry?.destination && !plane.data.on_ground) {
    const remaining = greatCircle([plane.data.longitude, plane.data.latitude],
                                  [geometry.destination.longitude, geometry.destination.latitude]).map((p) => map.project(...p));
    remaining[0] = here;
    route.planned.setAttribute("points", toPoints(remaining));
  } else {
    route.planned.setAttribute("points", "");
  }
  for (const node of route.airports.children) {
    const [x, y] = map.project(Number(node.dataset.lon), Number(node.dataset.lat));
    node.setAttribute("transform", `translate(${x.toFixed(3)} ${y.toFixed(3)}) scale(${upp})`);
  }
}

function placeAirports(stops) {
  const { airports } = routeLayer();
  airports.replaceChildren();
  stops.forEach((airport, index) => {
    const group = svgEl("g", { class: `airport ${index === 0 ? "origin" : index === stops.length - 1 ? "destination" : "stop"}` });
    group.dataset.lon = airport.longitude;
    group.dataset.lat = airport.latitude;
    const label = svgEl("text", { x: 9, y: 4 });
    label.textContent = `${airport.code}${airport.location ? " " + airport.location : ""}`;
    group.append(svgEl("circle", { r: 5 }), label);
    airports.append(group);
  });
}

async function loadFlight(icao, { fit = false } = {}) {
  const cached = flights.get(icao);
  if (!cached || Date.now() - cached.at > 120000) {
    const request = ++flightRequest;
    $("flight-status").textContent = "Loading the flight's track and route…";
    try {
      const response = await fetch(`/api/flight/${icao}${channel?.region ? `?region=${encodeURIComponent(channel.region)}` : ""}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error);
      flights.set(icao, { at: Date.now(), data });
    } catch (error) {
      if (request === flightRequest) $("flight-status").textContent = error.message || "The flight details could not be loaded.";
      return;
    }
    if (request !== flightRequest || selectedPlane !== icao) return;
  }
  const geometry = flightGeometry();
  routeLayer();
  placeAirports(geometry?.stops || []);
  renderPlane();
  if (fit && geometry) fitFlight(geometry);
}

function fitFlight({ plane, path, stops }) {
  const points = [...path, ...stops.map((s) => [s.longitude, s.latitude]), [plane.data.longitude, plane.data.latitude]]
    .map((p) => map.project(...p));
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
  map.fitBox([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], 0.2);
}

function renderStatus() {
  const status = $("sky-status");
  const count = (feed.aircraft || []).length;
  const messages = {
    disabled: "Aircraft positions are off. Start the demo with ATC_OPENSKY=1 to show OpenSky positions.",
    waiting: "Loading aircraft positions…",
    unavailable: "OpenSky did not respond. Showing the last positions received, if any.",
    rate_limited: `OpenSky's request limit was reached. Positions resume in about ${Math.ceil((feed.retry_in_s || 60) / 60)} min.`,
    ok: `${count} aircraft in ${feed.region || "the region"} from OpenSky Network, updated every ${feed.poll_s} s. ` +
      (reducedMotion.matches ? "Aircraft stay at their last reported positions between updates."
        : "Movement between updates is estimated from reported speed and track."),
  };
  status.textContent = messages[feed.status] || messages.unavailable;
  status.dataset.state = feed.status;
}

function renderPicker() {
  const picker = $("aircraft-pick");
  const options = [...planes.values()].filter((plane) => !plane.gone)
    .sort((a, b) => (a.data.callsign || "~" + a.data.icao24).localeCompare(b.data.callsign || "~" + b.data.icao24));
  picker.replaceChildren(el("option", "", options.length ? "Choose an aircraft" : "No aircraft listed"));
  picker.firstChild.value = "";
  for (const plane of options) {
    const option = el("option", "", plane.data.callsign ? `${plane.data.callsign} (${plane.data.icao24})` : `No callsign (${plane.data.icao24})`);
    option.value = plane.data.icao24;
    picker.append(option);
  }
  picker.value = selectedPlane || "";
  picker.disabled = !options.length;
}

$("aircraft-pick").addEventListener("change", (event) => selectPlane(event.target.value || null));
$("aircraft-close").addEventListener("click", () => selectPlane(null));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && selectedPlane && visible) selectPlane(null);
});

function selectPlane(icao) {
  if (selectedPlane === icao) return;
  const previous = planes.get(selectedPlane);
  previous?.node.classList.remove("selected");
  if (previous?.gone) {
    previous.node.remove();
    planes.delete(selectedPlane);
  }
  selectedPlane = icao;
  $("aircraft-pick").value = icao || "";
  if (!icao) {
    layer?.classList.remove("has-selection");
    $("aircraft-card").hidden = true;
    route.group?.classList.add("hidden");
    renderPicker();
    return;
  }
  const chosen = planes.get(icao);
  chosen?.node.classList.add("selected");
  if (chosen) layer.append(chosen.node); // Draw the open flight above the others.
  layer.classList.add("has-selection");
  $("aircraft-card").hidden = false;
  $("route-summary").replaceChildren();
  $("route-check").textContent = "";
  $("profile").replaceChildren();
  route.airports?.replaceChildren();
  renderPlane();
  loadFlight(icao, { fit: true });
  if (window.matchMedia("(max-width: 760px)").matches) $("aircraft-card").scrollIntoView({ behavior: reducedMotion.matches ? "auto" : "smooth" });
}

const feet = (m) => `${(Math.round(m / 0.3048 / 100) * 100).toLocaleString("en-US")} ft`;
const place = (airport) => [airport.location || airport.name, airport.code].filter(Boolean).join(" ");
const clock = (unix) => new Date(unix * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

function renderPlane() {
  const plane = planes.get(selectedPlane);
  if (!plane) return;
  const a = plane.data;
  const flight = flights.get(selectedPlane)?.data;
  const reference = flight?.reference;
  const airline = reference?.route?.airline;
  const airframe = reference?.aircraft;
  $("aircraft-callsign").textContent = a.callsign || "No callsign broadcast";
  $("aircraft-operator").textContent = [airline?.name || airframe?.operator, airframe?.model].filter(Boolean).join(", ")
    || (flight ? "Airline and aircraft type not in the reference data" : "");

  renderRoute(plane, flight);

  const seconds = Math.max(0, Math.round(Date.now() / 1000 - a.time_position));
  const altitude = a.on_ground ? "On the ground"
    : a.baro_altitude_m == null ? "Not reported"
    : `${feet(a.baro_altitude_m)} barometric (${Math.round(a.baro_altitude_m).toLocaleString("en-US")} m)`;
  const vertical = a.vertical_rate_ms == null ? "Not reported"
    : Math.abs(a.vertical_rate_ms) < 1 ? "Level"
    : `${a.vertical_rate_ms > 0 ? "Climbing" : "Descending"} ${Math.round(Math.abs(a.vertical_rate_ms) * 196.85 / 100) * 100} ft/min`;
  const rows = [
    ["Altitude", altitude],
    ["Ground speed", a.velocity_ms == null ? "Not reported" : `${Math.round(a.velocity_ms * 1.94384)} kt`],
    ["Track", a.true_track_deg == null ? "Not reported" : `${String(Math.round(a.true_track_deg) % 360).padStart(3, "0")}°`],
    ["Vertical", vertical],
    ["Squawk", a.squawk || "Not reported", true],
    ["Registration", airframe?.registration || (flight ? "Not in reference data" : "…"), Boolean(airframe?.registration)],
    ["Aircraft type", airframe?.type_icao ? `${airframe.type_icao}${airframe.year_built ? `, built ${airframe.year_built}` : ""}` : (flight ? "Not in reference data" : "…")],
    ["ICAO address", a.icao24, true],
    ["Registered in", a.origin_country || "Not reported"],
    ["Last position", plane.gone ? "Left the covered area. Showing its last reported position."
      : `${a.position_source || "Unknown source"}, ${seconds} s before this update`],
  ];
  const list = $("aircraft-facts");
  list.replaceChildren();
  for (const [term, value, mono] of rows) list.append(el("dt", "", term), el("dd", mono ? "mono" : "", value));

  // Link only live transmissions whose verified callsign exactly matches this aircraft.
  const key = normalizeCallsign(a.callsign);
  const linked = log.filter((entry) => entry.origin === "live" && entry.result.status === "explained"
    && key && normalizeCallsign(entry.result.callsign.designator || entry.result.callsign.raw) === key);
  const links = $("aircraft-links");
  links.replaceChildren();
  if (!linked.length) {
    links.append(el("li", "muted", channel?.kind === "live"
      ? "Nothing heard for this flight yet. A transmission appears here when its explained callsign exactly matches this aircraft's broadcast callsign."
      : "Choose a live feed to hear this area. Recordings and stand-in feeds are never linked to aircraft flying now."));
  }
  for (const entry of linked) {
    const item = el("li");
    item.append(...resultNodes(entry.result));
    links.append(item);
  }
}

function renderRoute(plane, flight) {
  const summary = $("route-summary");
  const check = $("route-check");
  const status = $("flight-status");
  if (!flight) return;
  status.textContent = "";
  const stops = (flight.reference?.route?.airports || []);
  const track = flight.track || {};
  const path = track.status === "ok" ? track.path : [];
  summary.replaceChildren();
  if (stops.length) {
    stops.forEach((airport, index) => {
      if (index) summary.append(el("span", "route-arrow", "to"));
      const stop = el("span", "route-stop");
      stop.append(el("span", "route-code", airport.code), el("span", "route-place", airport.location || airport.name || ""));
      summary.append(stop);
    });
  } else {
    summary.append(el("span", "muted", flight.reference?.status === "missing"
      ? "Route reference data is not installed."
      : "No planned route is filed for this callsign."));
  }

  // Compare the planned route with what the aircraft actually flew.
  const notes = [];
  const origin = stops[0], destination = stops.at(-1);
  const first = path[0];
  if (stops.length) notes.push("Planned route for this callsign from Virtual Radar Server standing data. It is not confirmed for today's flight.");
  if (first) {
    const start = `Track since ${clock(track.start_time ?? first.time)}`;
    if (located(origin)) {
      const km = Math.round(distanceKm([first.longitude, first.latitude], [origin.longitude, origin.latitude]));
      notes.push(km <= 25
        ? `${start} begins at ${place(origin)}, which matches the planned origin.`
        : `${start} begins ${km.toLocaleString("en-US")} km from ${place(origin)}. The planned route may not apply to this flight.`);
    } else {
      notes.push(`${start}, ${path.length} reported positions.`);
    }
  } else if (track.status === "rate_limited") {
    notes.push(`OpenSky's track limit was reached. The flown path returns in about ${Math.ceil((track.retry_in_s || 60) / 60)} min.`);
  } else if (track.status && track.status !== "ok") {
    notes.push("OpenSky has no track for this flight. The line shows positions received since you opened this page.");
  }
  if (located(destination) && !plane.data.on_ground) {
    const km = Math.round(distanceKm([plane.data.longitude, plane.data.latitude], [destination.longitude, destination.latitude]));
    notes.push(`${km.toLocaleString("en-US")} km in a straight line to ${place(destination)}.`);
  }
  check.textContent = notes.join(" ");
  drawProfile(path);
}

function drawProfile(path) {
  const box = $("profile");
  box.replaceChildren();
  const points = path.filter((p) => p.baro_altitude_m != null);
  $("profile-box").hidden = points.length < 2;
  if (points.length < 2) return;
  const width = 320, height = 90, pad = 4;
  const t0 = points[0].time, t1 = points.at(-1).time;
  const top = Math.max(...points.map((p) => p.baro_altitude_m), 1);
  const x = (t) => pad + ((t - t0) / Math.max(1, t1 - t0)) * (width - pad * 2);
  const y = (m) => height - pad - (m / top) * (height - pad * 2);
  const svg = svgEl("svg", { viewBox: `0 0 ${width} ${height}`, preserveAspectRatio: "none", class: "profile-chart",
                             role: "img", "aria-label": `Altitude over the flight, highest ${feet(top)}` });
  const line = points.map((p) => `${x(p.time).toFixed(1)},${y(p.baro_altitude_m).toFixed(1)}`).join(" ");
  svg.append(svgEl("polygon", { class: "profile-area", points: `${x(t0)},${height - pad} ${line} ${x(t1)},${height - pad}` }),
             svgEl("polyline", { class: "profile-line", points: line }));
  box.append(svg);
  $("profile-top").textContent = feet(top);
  $("profile-span").textContent = `${clock(t0)} to ${clock(t1)}`;
}

setInterval(() => {
  if (visible && selectedPlane) renderPlane();
}, 1000);
