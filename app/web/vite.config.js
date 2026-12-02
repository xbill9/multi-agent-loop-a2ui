import { defineConfig } from 'vite';

// `npm run build` writes the page into app/frontend, which main.py serves.
// `npm run dev` proxies /api to the web app on :8000.
export default defineConfig({
  // The A2UI renderer and its markdown sanitizer make one ~650 kB chunk.
  build: { outDir: '../frontend', emptyOutDir: true, chunkSizeWarningLimit: 1000 },
  server: { proxy: { '/api': process.env.APP_URL || 'http://localhost:8000' } },
});
