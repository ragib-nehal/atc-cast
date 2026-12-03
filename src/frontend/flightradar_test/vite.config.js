import { defineConfig } from 'vite';

const port = Number(process.env.ATC_RECORDING_PORT || 8770);
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  throw new Error('ATC_RECORDING_PORT must be a valid loopback port');
}
const target = `http://127.0.0.1:${port}`;
const proxy = {
  // Recordings, model info, and the Live tab's aircraft, flights, feeds, events, and audio.
  '^/(?:auth/chatgpt/start|api/(?:chatgpt/(?:status|models|model|signout)|clips/[A-Za-z0-9_-]+/interpret|clips(?:/[A-Za-z0-9_-]+/process)?|model|aircraft|flight/[0-9a-f]{6}|live/(?:feeds(?:/[a-z0-9_-]+/(?:audio|pcm|interpret))?|events|clips/[a-z0-9_-]+/\\d{4}-\\d{2}-\\d{2}/[0-9a-f]{32}\\.wav))|audio/[A-Za-z0-9_-]+)(?:\\?|$)': {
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

export default defineConfig({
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
});
