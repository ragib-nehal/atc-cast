// World map shared by the Live and Recordings views: Equal Earth basemap, verified
// coverage regions, and pan/zoom by pointer, wheel, pinch, buttons, and keyboard.

const SVG = "http://www.w3.org/2000/svg";
const A1 = 1.340264, A2 = -0.081106, A3 = 0.000893, A4 = 0.003796, M = Math.sqrt(3) / 2;
const X_MAX = 2.7064, Y_MAX = 1.3173, SCALE = 1000 / (2 * X_MAX);
export const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const DETAIL_WIDTH = 400;
const MIN_WIDTH = 12;

/** Same projection as scripts/build_basemap.py. */
export function project(lon, lat) {
  const lam = (lon * Math.PI) / 180;
  const theta = Math.asin(M * Math.sin((lat * Math.PI) / 180));
  const t2 = theta * theta, t6 = t2 * t2 * t2;
  const x = (lam * Math.cos(theta)) / (M * (A1 + 3 * A2 * t2 + t6 * (7 * A3 + 9 * A4 * t2)));
  const y = theta * (A1 + A2 * t2 + t6 * (A3 + A4 * t2));
  return [(x + X_MAX) * SCALE, (Y_MAX - y) * SCALE];
}

export function svgEl(tag, attributes = {}) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

let worldRequest = null;
export function loadWorld() {
  worldRequest ??= fetch("/world.json").then((response) => {
    if (!response.ok) throw new Error("Map unavailable");
    return response.json();
  });
  return worldRequest;
}

export function createMap({ figure, svg, world, regions, onRegion, regionFocusWidth = 150 }) {
  const listeners = new Set();
  const regionNodes = new Map();
  let view = null;
  let frame = 0;

  svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
  svg.replaceChildren(
    svgEl("rect", { x: -3000, y: -3000, width: 7000, height: 7000, class: "map-water" }),
    svgEl("path", { class: "map-land", d: world.land }),
    svgEl("path", { class: "map-detail", d: world.detail }),
  );
  const overlay = svgEl("g", { class: "map-overlay" });

  for (const [place, count] of regions) {
    const data = world.regions[place];
    if (!data) continue; // Only verified, mapped coverage gets a marker.
    const noun = count === 1 ? "recording" : "recordings";
    const group = svgEl("g", { class: "region", tabindex: "0", role: "button",
                               "aria-label": `${place}, ${count} ${noun}. Zoom to region.` });
    const label = svgEl("text", { class: "region-label" });
    label.textContent = place;
    const sub = svgEl("text", { class: "region-count" });
    sub.textContent = `${count} ${noun}`;
    group.append(svgEl("circle", { class: "region-target", fill: "transparent" }),
                 svgEl("circle", { class: "region-pulse" }), svgEl("circle", { class: "region-pulse" }),
                 svgEl("path", { class: "region-shape", d: data.d }), svgEl("circle", { class: "region-halo" }),
                 label, sub);
    const activate = (event) => {
      event.stopPropagation();
      zoomTo(place);
      onRegion?.(place);
    };
    group.addEventListener("click", activate);
    group.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        activate(event);
      }
    });
    svg.append(group);
    regionNodes.set(place, { node: group, data });
  }
  svg.append(overlay);

  const aspect = () => (svg.clientWidth || 1) / Math.max(1, svg.clientHeight || 1);
  const unitsPerPixel = () => (view ? Math.max(view[2] / (svg.clientWidth || 1), view[3] / (svg.clientHeight || 1)) : 1);
  const zoomed = () => Boolean(view) && view[2] < DETAIL_WIDTH;

  function fit(center, width) {
    width = Math.min(1000, Math.max(MIN_WIDTH, width));
    const height = width / aspect();
    return [center[0] - width / 2, center[1] - height / 2, width, height];
  }

  function worldView() {
    return fit([500, 228], Math.max(1000, 420 * aspect()) > 1000 ? 1000 : 1000);
  }

  function regionView(place, width = regionFocusWidth) {
    const [x, y, w, h] = regionNodes.get(place).data.box;
    return fit([x + w / 2, y + h / 2], width);
  }

  function set(next) {
    view = next;
    svg.setAttribute("viewBox", view.map((n) => n.toFixed(3)).join(" "));
    figure.classList.toggle("zoomed", zoomed());
    labelRegions();
    for (const listener of listeners) listener(view);
  }

  function animate(target, duration = 750) {
    cancelAnimationFrame(frame);
    if (!view || reducedMotion.matches) {
      set(target);
      return Promise.resolve();
    }
    const start = view;
    const began = performance.now();
    return new Promise((resolve) => {
      const step = (now) => {
        const t = Math.min(1, (now - began) / duration);
        const eased = 1 - Math.pow(1 - t, 3);
        // Zoom in log space so the scale change reads as steady movement.
        const width = Math.exp(Math.log(start[2]) + (Math.log(target[2]) - Math.log(start[2])) * eased);
        const k = Math.abs(target[2] - start[2]) > 1e-6 ? (width - start[2]) / (target[2] - start[2]) : eased;
        set(start.map((value, index) => value + (target[index] - value) * k));
        if (t < 1) frame = requestAnimationFrame(step);
        else resolve();
      };
      frame = requestAnimationFrame(step);
    });
  }

  function zoomTo(place, width) {
    if (!regionNodes.has(place)) return Promise.resolve();
    figure.dispatchEvent(new CustomEvent("mapzoom", { detail: { place } }));
    return animate(regionView(place, width));
  }

  function showWorld() {
    return animate(worldView());
  }

  function zoomAround(factor, point, smooth = false) {
    const [x, y, w, h] = view;
    const width = Math.min(1000, Math.max(MIN_WIDTH, w * factor));
    const f = width / w;
    const px = point ? point[0] : x + w / 2;
    const py = point ? point[1] : y + h / 2;
    const next = [px - (px - x) * f, py - (py - y) * f, width, h * f];
    return smooth ? animate(next, 300) : set(next);
  }

  function toMap(clientX, clientY) {
    const box = svg.getBoundingClientRect();
    const upp = unitsPerPixel();
    const cx = view[0] + view[2] / 2 + (clientX - box.left - box.width / 2) * upp;
    const cy = view[1] + view[3] / 2 + (clientY - box.top - box.height / 2) * upp;
    return [cx, cy];
  }

  function labelRegions() {
    const upp = unitsPerPixel();
    for (const { node, data } of regionNodes.values()) {
      const [x, y, w, h] = data.box;
      const cx = x + w / 2, cy = y + h / 2;
      const ring = Math.max(w, h) / 2 + (zoomed() ? 4 : 9) * upp;
      for (const circle of node.querySelectorAll("circle")) {
        circle.setAttribute("cx", cx);
        circle.setAttribute("cy", cy);
        circle.setAttribute("r", circle.classList.contains("region-target") ? Math.max(ring, 22 * upp) : ring);
      }
      const size = 14 * upp;
      const lx = zoomed() ? x + w + 6 * upp : cx + ring + 6 * upp;
      const label = node.querySelector(".region-label");
      const count = node.querySelector(".region-count");
      label.setAttribute("x", lx);
      label.setAttribute("y", cy - 2 * upp);
      label.setAttribute("font-size", size);
      count.setAttribute("x", lx);
      count.setAttribute("y", cy + size);
      count.setAttribute("font-size", size * 0.9);
    }
  }

  // Pointer pan and pinch zoom.
  const pointers = new Map();
  let pinch = null;
  let moved = false;
  svg.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    cancelAnimationFrame(frame);
    pointers.set(event.pointerId, [event.clientX, event.clientY]);
    moved = false;
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      pinch = { distance: Math.hypot(a[0] - b[0], a[1] - b[1]), width: view[2] };
    }
  });
  svg.addEventListener("pointermove", (event) => {
    const last = pointers.get(event.pointerId);
    if (!last) return;
    const now = [event.clientX, event.clientY];
    if (!moved && Math.hypot(now[0] - last[0], now[1] - last[1]) < 4) return;
    if (!moved) svg.setPointerCapture(event.pointerId);
    moved = true;
    pointers.set(event.pointerId, now);
    if (pointers.size === 2 && pinch) {
      const [a, b] = [...pointers.values()];
      const distance = Math.hypot(a[0] - b[0], a[1] - b[1]);
      const target = pinch.width * (pinch.distance / Math.max(1, distance));
      zoomAround(target / view[2], toMap((a[0] + b[0]) / 2, (a[1] + b[1]) / 2));
    } else if (pointers.size === 1) {
      const upp = unitsPerPixel();
      set([view[0] - (now[0] - last[0]) * upp, view[1] - (now[1] - last[1]) * upp, view[2], view[3]]);
    }
  });
  const release = (event) => {
    pointers.delete(event.pointerId);
    if (pointers.size < 2) pinch = null;
  };
  svg.addEventListener("pointerup", release);
  svg.addEventListener("pointercancel", release);
  // A drag must not also count as a click on a region or aircraft.
  svg.addEventListener("click", (event) => {
    if (moved) {
      event.stopPropagation();
      event.preventDefault();
      moved = false;
    }
  }, true);
  svg.addEventListener("wheel", (event) => {
    event.preventDefault();
    cancelAnimationFrame(frame);
    zoomAround(Math.pow(1.0018, event.deltaY), toMap(event.clientX, event.clientY));
  }, { passive: false });

  const resize = new ResizeObserver(() => {
    if (!view) return;
    set(fit([view[0] + view[2] / 2, view[1] + view[3] / 2], view[2]));
  });
  resize.observe(svg);

  set(worldView());

  /** Fit a box of map units, padded, keeping the view's aspect. */
  function fitBox([x0, y0, x1, y1], padding = 0.18, duration = 900) {
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const width = Math.max((x1 - x0) * (1 + padding * 2), (y1 - y0) * (1 + padding * 2) * aspect(), MIN_WIDTH * 2);
    return animate(fit([cx, cy], width), duration);
  }

  return {
    svg, overlay, project, fitBox, unitsPerPixel, zoomed, zoomTo, showWorld, animate, toMap,
    destroy() {
      resize.disconnect();
      cancelAnimationFrame(frame);
      listeners.clear();
    },
    view: () => view,
    zoomIn: () => zoomAround(1 / 1.8, null, true),
    zoomOut: () => zoomAround(1.8, null, true),
    onView: (listener) => listeners.add(listener),
    hasRegion: (place) => regionNodes.has(place),
    markRegion(place) {
      for (const [name, { node }] of regionNodes) node.classList.toggle("selected", name === place);
    },
  };
}

/** Wire the standard zoom buttons that sit inside a map figure. */
export function mapControls(map, figure) {
  const controls = document.createElement("div");
  controls.className = "map-controls";
  const make = (label, text, action) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "map-control";
    button.setAttribute("aria-label", label);
    button.title = label;
    button.textContent = text;
    button.addEventListener("click", action);
    controls.append(button);
    return button;
  };
  make("Zoom in", "+", () => map.zoomIn());
  make("Zoom out", "−", () => map.zoomOut());
  const world = make("Show whole world", "World", () => map.showWorld());
  world.classList.add("map-control-text");
  figure.append(controls);
  figure.addEventListener("keydown", (event) => {
    if (event.target.closest(".region, .aircraft, button")) return;
    if (event.key === "+" || event.key === "=") map.zoomIn();
    else if (event.key === "-") map.zoomOut();
    else return;
    event.preventDefault();
  });
}
