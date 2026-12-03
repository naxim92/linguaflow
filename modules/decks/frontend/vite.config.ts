import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

// Local development proxies the Decks API so the browser stays same-origin.
// DECKS_API_PROXY_TARGET defaults to the Compose API published on loopback.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const target = env.DECKS_API_PROXY_TARGET || 'http://localhost:8000';
  return {
    plugins: [react()],
    server: {
      proxy: {
        '/api/v1/decks': { target, changeOrigin: false },
        '/health': { target, changeOrigin: false },
      },
    },
  };
});
