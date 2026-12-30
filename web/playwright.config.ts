// Recorre la aplicación ya arrancada: `docker compose up -d --wait` y luego `npm run e2e`.
import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL: process.env.WEB ?? 'http://localhost:8095',
    locale: 'es-ES',
    trace: 'retain-on-failure',
    // Para que haya WebGL también en un servidor sin tarjeta gráfica
    launchOptions: { args: ['--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] },
  },
  projects: [
    {
      name: 'ordenador',
      testIgnore: /movil/,
      use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } },
    },
    { name: 'movil', testMatch: /movil/, use: { ...devices['Pixel 7'] } },
  ],
});
