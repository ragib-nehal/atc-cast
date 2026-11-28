import { defineConfig } from 'vite';

export default defineConfig({
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('/us-atlas/') || id.includes('/world-atlas/')) return 'basemap-data';
          if (id.endsWith('/src/data/towers.json')) return 'tower-data';
        },
      },
    },
  },
});
