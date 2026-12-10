import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

// En développement, les appels à /api sont relayés vers l'API FastAPI (port 8000).
// En production, le front compilé (dist/) est servi par l'API elle-même.
export default defineConfig({
  plugins: [svelte()],
  server: {
    port: 5173,
    proxy: { '/api': 'http://localhost:8000' },
  },
  build: { outDir: 'dist' },
});
