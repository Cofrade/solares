import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  // En desarrollo la API va aparte; en Docker las dos cosas salen del mismo puerto
  server: { port: 5180, proxy: { '/api': process.env.API ?? 'http://127.0.0.1:8095' } },
  build: { target: 'es2024', chunkSizeWarningLimit: 1500 },
});
