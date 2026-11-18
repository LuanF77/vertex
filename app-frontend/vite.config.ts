import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const require = createRequire(import.meta.url);

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  resolve: {
    // The published bundle contains worker URLs pointing to its build's public
    // directory. Build the shipped source so Vite resolves those workers here.
    alias: {
      'helios-web': resolve(dirname(require.resolve('helios-web')), '../src/index.js'),
    },
  },
  optimizeDeps: {
    exclude: ['helios-web', 'helios-network'],
  },
});
