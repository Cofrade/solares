import { fileURLToPath } from 'node:url';
import { type Page, test as base, expect } from '@playwright/test';
import type { Controlador } from '../src/mapa/controlador.ts';

declare global {
  interface Window {
    solares: Controlador;
  }
}

// Un trozo de terreno liso a 1.000 metros, con el formato de las teselas de relieve del IGN
const RELIEVE = fileURLToPath(new URL('relieve.png', import.meta.url));

/** Hace de IGN: se prueba la aplicación, no lo rápido que van hoy sus servidores. */
export async function sinSalirAlIgn(page: Page) {
  await page.route(/idee\.es|ign\.es/, (ruta) =>
    /vt-mapabase/.test(ruta.request().url())
      ? ruta.fulfill({ status: 204 })
      : ruta.fulfill({ path: RELIEVE, headers: { 'Access-Control-Allow-Origin': '*' } }),
  );
}

/** Cada prueba empieza con la aplicación abierta, y falla si la consola se queja. */
export const test = base.extend<{ app: Page }>({
  app: async ({ page }, use) => {
    const quejas: string[] = [];
    page.on('pageerror', (e) => quejas.push(String(e)));
    page.on('console', (m) => {
      // Una tesela del IGN que no llega no es un fallo nuestro
      if (m.type() === 'error' && !/idee\.es|ign\.es|Failed to load resource/.test(m.text())) {
        quejas.push(m.text());
      }
    });
    await sinSalirAlIgn(page);
    await page.goto('/');
    await expect(page.locator('.fila.parcela').first()).toBeVisible();
    await use(page);
    expect(quejas).toEqual([]);
  },
});

export const MEJOR = '19065E50300020';
export const fila = (page: Page, referencia: string) =>
  page.locator(`[data-referencia="${referencia}"]`);
export const cuantas = async (page: Page) =>
  Number((await page.locator('.resumen h2').innerText()).replace(/\D/g, ''));

/** 0 es mirar en vertical; 90, al horizonte. */
export const inclinacion = (page: Page) => page.evaluate(() => window.solares.mapa.getPitch());

/** Los números salen cuando el mapa ya tiene las parcelas y está encuadrado. */
export const mapaListo = (page: Page) =>
  page.waitForFunction(() => {
    const { mapa } = window.solares;
    return document.querySelector('.numero') && mapa.loaded() && !mapa.isMoving();
  });

/** Dónde se ve una parcela en la pantalla, para poder pulsarla en el mapa. */
export async function enPantalla(page: Page, referencia: string) {
  await mapaListo(page);
  return page.evaluate(async (r) => {
    const { mapa } = window.solares;
    const capa = (await fetch('/api/mapa').then((x) => x.json())) as {
      features: { properties: { referencia: string; x: number; y: number } }[];
    };
    const p = capa.features.find((f) => f.properties.referencia === r)!.properties;
    const caja = mapa.getContainer().getBoundingClientRect();
    const punto = mapa.project([p.x, p.y]);
    return { x: caja.x + punto.x, y: caja.y + punto.y };
  }, referencia);
}
export { expect };
