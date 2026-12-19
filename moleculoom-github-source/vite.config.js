import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq, req) => {
            if (!req.headers['x-forwarded-host']) {
              proxyReq.setHeader('x-forwarded-host', req.headers['x-original-host'] || req.headers.host || '');
            }
            if (!req.headers['x-forwarded-proto']) {
              proxyReq.setHeader('x-forwarded-proto', req.socket.encrypted ? 'https' : 'http');
            }
          });
        },
      },
    },
  },
  build: { outDir: 'dist', emptyOutDir: true },
});
