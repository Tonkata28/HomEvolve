import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { copyFileSync, existsSync, mkdirSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { Agent } from 'node:https';
import { defineConfig, type Plugin } from 'vite';
import { version } from './package.json';

/**
 * Tesseract (OCR of the house book, src/lib/ocr.ts) would otherwise download its worker and
 * engine from a CDN on first use. Served from the app instead, OCR works without that site, on a
 * phone with a weak connection, and nothing is fetched from a third party. The language data
 * (public/ocr/lang) is kept in the repository; the code is copied here from node_modules.
 */
function ocrAssets(): Plugin {
  const copy = () => {
    const require = createRequire(import.meta.url);
    const target = path.resolve(__dirname, 'public/ocr');
    mkdirSync(target, { recursive: true });
    const worker = require.resolve('tesseract.js/dist/worker.min.js');
    const core = path.dirname(require.resolve('tesseract.js-core/package.json', { paths: [path.dirname(worker)] }));
    const files: [string, string][] = [
      [worker, 'worker.min.js'],
      // The LSTM engine, with and without SIMD; Tesseract picks the one the device supports.
      ...['tesseract-core-lstm.wasm.js', 'tesseract-core-simd-lstm.wasm.js'].map(
        (name): [string, string] => [path.join(core, name), name],
      ),
    ];
    for (const [from, name] of files) {
      const to = path.join(target, name);
      if (!existsSync(to)) copyFileSync(from, to);
    }
  };
  return { name: 'ocr-assets', buildStart: copy, configureServer: copy };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), ocrAssets()],
  // Shown under „Помощ“ → „Версия“.
  define: { __APP_VERSION__: JSON.stringify(version) },
  server: {
    port: 5173, strictPort: true,
    // Opt-in local development: browser uses same-origin /api, ESP32 uses verified WSS.
    proxy: process.env.HOMEVOLVE_LOCAL_TLS_CA ? {
      '/api': {
        target: 'https://127.0.0.1:3443', ws: true, secure: true,
        agent: new Agent({ ca: readFileSync(process.env.HOMEVOLVE_LOCAL_TLS_CA) }),
      },
    } : undefined,
  },
  preview: { port: 4173, strictPort: true },
  build: { outDir: 'dist', sourcemap: true },
});
