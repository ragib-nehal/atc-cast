// The one command that starts the local recording and live service where this app looks for it.
// The port must match the Vite proxy default in vite.config.js (ATC_RECORDING_PORT || 8770);
// `./scripts/dev demo` on its own starts on the demo's default port, 8765, which the proxy never reaches.
export const DEMO_PORT = 8770;
export const DEMO_COMMAND = `./scripts/dev demo --port ${DEMO_PORT}`;
