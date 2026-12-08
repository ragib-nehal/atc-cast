// The one command that starts the local recording and live service where this app looks for it.
// The port must match the Vite proxy default in vite.config.js (ATC_RECORDING_PORT || 8770)
// and the demo's own default (DEFAULT_PORT in src/atc_input/demo.py).
export const DEMO_PORT = 8770;
export const DEMO_COMMAND = `./scripts/dev demo --port ${DEMO_PORT}`;
