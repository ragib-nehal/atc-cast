// Rendering for one demo result (data/schemas/demo_result.schema.json), shared by both views.
import { svgEl } from "./map.js";

export const STATUS_LABEL = { explained: "Explained", uncertain: "Uncertain", unsupported: "Unsupported" };
export const NEXT_STEP = {
  explained: "This comes from the machine transcript below. Replay the recording to check it.",
  uncertain: "No explanation is shown. Replay the recording and compare it with the transcript.",
  unsupported: "This demo explains one altitude or heading instruction. Choose another recording.",
};
const ICONS = {
  explained: "M10 1.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zm-1.2 12.3L5 10l1.4-1.4 2.4 2.4 4.8-4.8L15 7.6z",
  uncertain: "M10 1.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zm1 13.5H9v-2h2zm1.6-6.2c-.5.6-1.6 1.1-1.6 2.2H9c0-1.9 1.4-2.6 1.9-3.1.6-.6.3-1.7-.9-1.7-.8 0-1.4.6-1.4 1.4H6.8c0-1.9 1.4-3.2 3.2-3.2 2.6 0 3.6 2.6 2.6 4.4z",
  unsupported: "M10 1.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM4 10a6 6 0 0 1 9.5-4.9l-8.4 8.4A6 6 0 0 1 4 10zm6 6a6 6 0 0 1-3.5-1.1l8.4-8.4A6 6 0 0 1 10 16z",
};

export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** Icon plus word, so the state never depends on color alone. */
export function fillState(node, status) {
  node.className = `state ${status}`;
  const icon = svgEl("svg", { viewBox: "0 0 20 20", "aria-hidden": "true", focusable: "false" });
  icon.append(svgEl("path", { d: ICONS[status], fill: "currentColor", "fill-rule": "evenodd" }));
  node.replaceChildren(icon, STATUS_LABEL[status]);
  return node;
}

/**
 * Split the explanation into text and evidence buttons. Only text that matches the
 * validated callsign exactly is tagged; otherwise the sentence is returned unchanged.
 */
export function explanationNodes(result, makeToken) {
  const match = /^(The controller (?:confirms radar contact and )?tells )(.+?)( to )(.+)(\.)$/.exec(result.explanation || "");
  const shown = result.callsign?.written ?? result.callsign?.raw;
  if (result.status !== "explained" || !match || match[2] !== shown || result.commands.length !== 1) {
    return [document.createTextNode(result.explanation ?? result.reason)];
  }
  const callsign = makeToken("callsign", "token callsign");
  callsign.textContent = match[2];
  const instruction = makeToken("command", "token");
  for (const part of match[4].split(/(\d[\d,]*°?)/)) {
    if (!part) continue;
    instruction.append(/\d/.test(part[0]) ? el("span", "num", part) : document.createTextNode(part));
  }
  return [document.createTextNode(match[1]), callsign, document.createTextNode(match[3]), instruction,
          document.createTextNode(match[5])];
}

/** Raw machine text with evidence spans marked; the characters themselves are never changed. */
export function fillTranscript(node, result) {
  const text = result.transcript_raw;
  node.replaceChildren();
  if (!text.trim()) {
    node.textContent = "No speech was transcribed.";
    return;
  }
  const marks = [];
  const add = (role, span) => {
    if (Array.isArray(span) && span[0] >= 0 && span[0] < span[1] && span[1] <= text.length) marks.push({ role, span });
  };
  if (result.status === "explained") {
    add("callsign", result.callsign?.span);
    for (const command of result.commands) {
      add("command", command.span);
      add("value", command.value_span);
    }
  }
  // Hide only edge whitespace so it does not read as indentation.
  const lead = text.length - text.trimStart().length;
  const trail = text.trimEnd().length;
  const cuts = [...new Set([0, lead, trail, text.length, ...marks.flatMap((m) => m.span)])].sort((a, b) => a - b);
  for (let i = 0; i < cuts.length - 1; i += 1) {
    const [start, end] = [cuts[i], cuts[i + 1]];
    const roles = marks.filter((m) => m.span[0] <= start && end <= m.span[1]).map((m) => m.role);
    const piece = text.slice(start, end);
    if (end <= lead || start >= trail) node.append(el("span", "ws", piece));
    else if (!roles.length) node.append(piece);
    else node.append(el("span", ["ev", ...roles.map((r) => `ev-${r}`)].join(" "), piece));
  }
}

/** Spoken "CSA 827" and ADS-B "CSA827" compare equal; mirrors atc_input.live.normalize_callsign. */
export function normalizeCallsign(value) {
  return value ? value.replace(/\s+/g, "").toUpperCase() || null : null;
}
