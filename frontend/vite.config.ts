import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig, type Plugin } from 'vite';

function interfaceHorsConnexion(): Plugin {
  const publics = [
    '/favicon.svg',
    '/edf-logo.svg',
    '/fonts/Frutiger.ttf',
    '/fonts/Frutiger_bold.ttf',
  ];
  return {
    name: 'interface-hors-connexion',
    apply: 'build',
    enforce: 'post',
    generateBundle(_, bundle) {
      const source = readFileSync(new URL('./service-worker.js', import.meta.url), 'utf8');
      const fichiers = [
        '/',
        ...publics,
        ...Object.keys(bundle)
          .filter((nom) => nom.startsWith('assets/'))
          .map((nom) => `/${nom}`),
      ];
      const revision = createHash('sha256')
        .update(source)
        .update(JSON.stringify(fichiers))
        .update(readFileSync(new URL('./index.html', import.meta.url)));
      for (const nom of publics)
        revision.update(readFileSync(new URL(`./public${nom}`, import.meta.url)));
      const code = [
        `const REVISION = ${JSON.stringify(revision.digest('hex').slice(0, 16))};`,
        `const FICHIERS = ${JSON.stringify(fichiers)};`,
        source,
      ].join('\n');
      this.emitFile({ type: 'asset', fileName: 'sw.js', source: code });
    },
  };
}

// En développement, les appels à /api sont relayés vers l'API FastAPI (port 8000).
// En production, le front compilé (dist/) est servi par l'API elle-même.
export default defineConfig({
  plugins: [svelte(), interfaceHorsConnexion()],
  server: {
    port: 5173,
    proxy: { '/api': 'http://localhost:8000' },
  },
  build: { outDir: 'dist' },
});
