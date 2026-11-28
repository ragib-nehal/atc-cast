import { defineConfig } from 'vite';

const port = Number(process.env.ATC_RECORDING_PORT || 8770);
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  throw new Error('ATC_RECORDING_PORT must be a valid loopback port');
}
const target = `http://127.0.0.1:${port}`;
const proxy = {
  '^/(?:api/clips(?:/[A-Za-z0-9_-]+/process)?|audio/[A-Za-z0-9_-]+)(?:\\?|$)': {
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
