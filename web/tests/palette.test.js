import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

const css = await readFile(new URL('../src/styles.css', import.meta.url), 'utf8');
const root = css.slice(css.indexOf(':root {'), css.indexOf('}', css.indexOf(':root {')));
const tokens = Object.fromEntries([...root.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/gi)].map(([, name, hex]) => [name, hex]));

function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a, b) => {
  const [hi, lo] = [luminance(tokens[a]), luminance(tokens[b])].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

// Text pairs need WCAG AA (4.5:1); the focus ring and strip edges are interface parts (3:1).
const TEXT = [
  ['ink', 'page'], ['ink', 'surface'], ['ink-2', 'page'], ['ink-2', 'surface'],
  ['nav-ink', 'nav'], ['surface', 'primary'], ['surface', 'signal'], ['signal-ink', 'signal-wash'],
  ['explained', 'explained-wash'], ['uncertain', 'uncertain-wash'], ['unsupported', 'unsupported-wash'],
  ['ink', 'strip'], ['ink-2', 'strip'], ['error', 'surface'],
  // Mint bands and hovers, and white headings on the deep-teal globe panel.
  ['ink', 'mint'], ['ink-2', 'mint'], ['ink', 'mint-strong'], ['surface', 'nav'], ['nav-ink', 'nav-hover'],
  // Violet accent: links and on-air text on white, the accent on mint.
  ['signal-ink', 'surface'], ['signal-ink', 'page'],
];
const UI = [['focus', 'surface'], ['focus', 'page'], ['uncertain-edge', 'strip'], ['signal-line', 'surface'],
  // Map marks: navy aircraft and towers, steel selection and on-air points, on water and land.
  ['ink', 'water'], ['ink', 'land'], ['signal', 'water'], ['signal', 'land'], ['signal', 'mint'],
  // Home globe: beacon-green tower dots on the pale sphere, and their white ring on the steel hexagons.
  ['beacon', 'surface'], ['surface', 'land-dot']];
// Map place names are text on the basemap.
TEXT.push(['map-ink', 'water'], ['map-ink', 'land']);

test('every token in the pairs is a defined hex colour', () => {
  for (const name of [...TEXT, ...UI].flat()) assert.ok(tokens[name], `--${name} is missing`);
});

for (const [fg, bg] of TEXT) {
  test(`--${fg} on --${bg} meets AA for text`, () => assert.ok(contrast(fg, bg) >= 4.5, contrast(fg, bg).toFixed(2)));
}
for (const [fg, bg] of UI) {
  test(`--${fg} on --${bg} meets 3:1 for interface parts`, () => assert.ok(contrast(fg, bg) >= 3, contrast(fg, bg).toFixed(2)));
}

test('the canvas map colours mirror the CSS basemap tokens', async () => {
  const { MAP_COLORS } = await import('../src/map/mapStyle.js');
  const { GLOBE_COLORS } = await import('../src/map/globe.js');
  assert.deepEqual(MAP_COLORS, { land: tokens.land, water: tokens.water, shore: tokens.shore, ink: tokens['map-ink'] });
  assert.equal(GLOBE_COLORS.land, tokens.land);
  assert.equal(GLOBE_COLORS.dot, tokens['land-dot']);
  assert.equal(GLOBE_COLORS.signal, tokens.signal);
  assert.equal(GLOBE_COLORS.beacon, tokens.beacon);
});
