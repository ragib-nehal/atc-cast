import { createReadStream, statSync } from 'node:fs';
import { extname, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, loadEnv } from 'vite';

const here = fileURLToPath(new URL('.', import.meta.url));
// The repository's local .env (gitignored; see .env.example) is read here too, so `npm run dev`
// finds the data root's replay and the recording server without exported variables. Only the
// ATC_ keys and the context-service address are read, and the shell's own values win.
const localEnv = loadEnv('development', resolve(here, '..'), ['ATC_', 'VITE_ATC_CONTEXT_API']);
const env = (name) => process.env[name] ?? localEnv[name];
// data/context.json (the saved snapshot) is served from ATC_APP_DATA_DIR first,
// then from the synthetic fixtures. The page labels fixture context as
// illustrative. Point ATC_APP_DATA_DIR at a locally captured folder
// (e.g. data/local/app); never commit it.
const samplesDir = resolve(here, '../data/samples/app');
const dataDirs = [env('ATC_APP_DATA_DIR') && resolve(env('ATC_APP_DATA_DIR')), samplesDir].filter(Boolean);
// A replay export (python -m atc_release.replay; docs/guides/REPLAY_RELEASE.md): its data/clips.json
// and audio/<clip_id>.wav let Recordings play saved results without the Python server. The
// synthetic clips.json fixture is never served: it would show invented clips as recordings.
const replayDir = env('ATC_APP_REPLAY_DIR') && resolve(env('ATC_APP_REPLAY_DIR'));
// The local context service (python -m atc_api). When set, /api/context is proxied to
// it and the page asks it before the saved context.json. Local only; see
// docs/guides/LIVE_DATA_INTEGRATION.md.
const contextApi = env('VITE_ATC_CONTEXT_API');

const port = Number(env('ATC_RECORDING_PORT') || 8770);
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  throw new Error('ATC_RECORDING_PORT must be a valid loopback port');
}
const target = `http://127.0.0.1:${port}`;
const proxy = {
  // Recordings, model info, and the Live tab's aircraft, flights, feeds, events, and audio.
  '^/(?:auth/chatgpt/start|api/(?:chatgpt/(?:status|models|model|signout)|clips/[A-Za-z0-9_-]+/interpret|clips(?:/[A-Za-z0-9_-]+/process)?|model|aircraft|flight/[0-9a-f]{6}|live/(?:feeds(?:/[a-z0-9_-]+/(?:pcm|interpret|tower))?|events|clips/[a-z0-9_-]+/\\d{4}-\\d{2}-\\d{2}/[0-9a-f]{32}\\.wav))|audio/[A-Za-z0-9_-]+)(?:\\?|$)': {
    target,
    changeOrigin: true,
    configure(server) {
      server.on('proxyReq', (outgoing, incoming) => {
        // Preserve the Python server's Origin check across the loopback proxy.
        if (incoming.headers.origin === `http://${incoming.headers.host}`) {
          outgoing.setHeader('Origin', target);
        }
      });
    },
  },
};
if (contextApi) {
  // The service answers only its own loopback Host, so rewrite Host to match it.
  proxy['/api/context'] = { target: contextApi, changeOrigin: true };
}

const TYPES = { '.json': 'application/json', '.wav': 'audio/wav' };

/** The first file named `name` inside one of `dirs`, never outside them. */
function findFile(dirs, name) {
  return dirs.map((dir) => resolve(dir, name)).find((candidate, index) => {
    try {
      return candidate.startsWith(dirs[index] + sep) && statSync(candidate).isFile();
    } catch {
      return false;
    }
  });
}

function send(res, file) {
  res.setHeader('Content-Type', TYPES[extname(file)]);
  res.setHeader('Cache-Control', 'no-store');
  createReadStream(file).pipe(res);
}

function serveData(middlewares) {
  middlewares.use('/data', (req, res, next) => {
    const name = decodeURIComponent((req.url ?? '/').split('?')[0]).replace(/^\/+/, '');
    const dirs = name === 'clips.json' ? [replayDir && resolve(replayDir, 'data')].filter(Boolean) : dataDirs;
    const file = findFile(dirs, name);
    if (!file || extname(file) !== '.json') return next();
    send(res, file);
  });
  // Only <clip_id>.wav: the Python server's /audio/<clip_id> (no extension) stays proxied.
  middlewares.use('/audio', (req, res, next) => {
    const name = decodeURIComponent((req.url ?? '/').split('?')[0]).replace(/^\/+/, '');
    const file = replayDir && /^[A-Za-z0-9_-]+\.wav$/.test(name) && findFile([resolve(replayDir, 'audio')], name);
    if (!file) return next();
    send(res, file);
  });
}

function contextData() {
  return {
    name: 'atc-context-data',
    configureServer: (server) => serveData(server.middlewares),
    configurePreviewServer: (server) => serveData(server.middlewares),
  };
}

export default defineConfig(({ command }) => ({
  plugins: [contextData()],
  // Vite exposes VITE_ keys to the page only from web/.env, so pass the root .env's
  // context address through too; the page then asks /api/context. Dev server only:
  // a build never bakes in a loopback address.
  define: command === 'serve' && contextApi
    ? { 'import.meta.env.VITE_ATC_CONTEXT_API': JSON.stringify(contextApi) }
    : {},
  server: { host: '127.0.0.1', proxy },
  preview: { host: '127.0.0.1', proxy },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.endsWith('/src/data/towers.json')) return 'tower-data';
        },
      },
    },
  },
}));
