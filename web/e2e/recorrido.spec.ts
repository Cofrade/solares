import {
  cuantas,
  enPantalla,
  expect,
  fila,
  inclinacion,
  mapaListo,
  MEJOR,
  sinSalirAlIgn,
  test,
} from './comun.ts';

test('la lista llega ordenada y los filtros la acortan', async ({ app }) => {
  const notas = (await app.locator('.fila.parcela .nota').allInnerTexts()).map(Number);
  expect(notas).toEqual([...notas].sort((a, b) => b - a));
  await expect(app.locator('.fila.parcela').first()).toHaveAttribute('data-referencia', MEJOR);

  const antes = await cuantas(app);
  const mando = app.getByRole('slider', { name: 'Tamaño mínimo' });
  await mando.focus();
  for (let i = 0; i < 4; i++) await mando.press('ArrowRight');
  await expect.poll(() => cuantas(app)).toBeLessThan(antes);
});

test('la ficha explica la nota y casa con la lista', async ({ app }) => {
  await fila(app, MEJOR).click();
  const ficha = app.getByRole('complementary', { name: 'Ficha de la parcela' });
  const nota = Number(await fila(app, MEJOR).locator('.nota').innerText());
  await expect(ficha.locator('header .nota')).toHaveText(`${nota}`);
  const puntos = (await ficha.locator('.cuentas strong').allInnerTexts()).map(Number);
  expect(puntos.reduce((a, b) => a + b)).toBe(nota);
  await expect(ficha.locator('.motivo .firma')).toBeVisible({ timeout: 40_000 });
  await app.keyboard.press('Escape');
  await expect(ficha).toBeHidden();
});

test('cambiar los pesos cambia las notas', async ({ app }) => {
  // Está pegada a la subestación pero en cuesta: si la distancia cuenta menos, baja
  const nota = fila(app, '19065E50300001').locator('.nota');
  const antes = await nota.innerText();
  const tirador = app.getByRole('slider', { name: 'Peso entre distancia y pendiente' });
  await tirador.focus();
  for (let i = 0; i < 6; i++) await tirador.press('Shift+ArrowLeft');
  await expect(app.locator('.titulos .columna').first()).toContainText('15');
  await expect(app.locator('.titulos .columna').nth(1)).toContainText('65');
  await expect(nota).not.toHaveText(antes);
  await app.getByRole('button', { name: 'Pesos de partida' }).click();
  await expect(nota).toHaveText(antes);
});

test('elegir en el mapa es lo mismo que elegir en la lista', async ({ app }) => {
  const segunda = (await app.locator('.fila.parcela').nth(2).getAttribute('data-referencia'))!;
  const { x, y } = await enPantalla(app, segunda);
  await app.mouse.click(x + 14, y + 14); // al lado del número, que no se puede pulsar
  await expect(fila(app, segunda)).toHaveAttribute('aria-pressed', 'true');
  await expect(app.locator('.ficha .datos')).toContainText(segunda);
});

test('una frase coloca los mandos y se puede deshacer', async ({ app }) => {
  const antes = await cuantas(app);
  await app.getByRole('textbox').fill('Llano, de más de 15 ha y a menos de 4 km de la red');
  await app.getByRole('button', { name: 'Buscar' }).click();
  await expect(app.locator('.respuesta')).toContainText('desde 15 ha', { timeout: 40_000 });
  await expect(app.locator('.filtro output')).toHaveText([/^4\s*km$/, /^3\s*%$/, /^15\s*ha$/]);
  await expect.poll(() => cuantas(app)).toBeLessThan(antes);
  await app.getByRole('button', { name: 'Deshacer' }).click();
  await expect.poll(() => cuantas(app)).toBe(antes);
});

test('una parcela descartada dice por qué', async ({ app }) => {
  await mapaListo(app);
  const descartada = await app.evaluate(async () => {
    const capa = await fetch('/api/mapa').then((r) => r.json());
    const { mapa } = window.solares;
    const caja = mapa.getContainer().getBoundingClientRect();
    // Una descartada que se vea entera en este momento
    return capa.features
      .map((f: { properties: Record<string, never> }) => f.properties)
      .filter((p: { descarte?: string }) => p.descarte)
      .find((p: { x: number; y: number }) => {
        const { x, y } = mapa.project([p.x, p.y]);
        const arriba = document.elementFromPoint(caja.x + x, caja.y + y);
        return x > 60 && y > 80 && x < caja.width - 60 && y < caja.height - 60 && arriba?.tagName === 'CANVAS';
      }).referencia as string;
  });
  const { x, y } = await enPantalla(app, descartada);
  await app.mouse.click(x, y);
  await expect(app.locator('.ficha')).toContainText('Por qué no se puntúa');
  await expect(app.locator('.ficha .datos')).toContainText(descartada);
});

test.describe('bajada', () => {
  // Más pequeña: sin tarjeta gráfica, el relieve lo dibuja el procesador
  test.use({ viewport: { width: 960, height: 640 } });

  test('se baja a la parcela y se vuelve al mismo sitio', async ({ app }) => {
    await fila(app, MEJOR).click();
    await expect(app.locator('.tramo')).toBeVisible();
    await mapaListo(app);
    const sitio = () =>
      app.evaluate(() => {
        const { mapa } = window.solares;
        return [mapa.getZoom(), ...mapa.getCenter().toArray(), mapa.getPitch()].map((v) => v.toFixed(4));
      });
    const antes = await sitio();
    await app.getByRole('button', { name: 'Bajar a la parcela' }).click();
    await app.waitForFunction(() => window.solares.abajo, null, { timeout: 40_000 });
    await expect.poll(() => inclinacion(app)).toBeGreaterThan(80);
    await app.getByRole('button', { name: 'Volver al mapa' }).click();
    await expect(app.getByRole('button', { name: 'Bajar a la parcela' })).toBeVisible();
    await expect.poll(sitio, { timeout: 30_000 }).toEqual(antes);
  });

  test('si el relieve llega cuando ya se ha aterrizado, la cámara sube con él', async ({ page }) => {
    let llega = () => {};
    const relieve = new Promise<void>((r) => (llega = r));
    await sinSalirAlIgn(page);
    await page.route(/xyz-mdt/, (ruta) => relieve.then(() => ruta.fallback()));
    await page.route(/pnoa/, () => {}); // y la foto no llega nunca
    await page.goto('/');
    await fila(page, MEJOR).click();
    await page.getByRole('button', { name: 'Bajar a la parcela' }).click();
    await page.waitForFunction(() => window.solares.abajo, null, { timeout: 40_000 });

    llega();
    const cota = () =>
      page.evaluate(() => {
        const { mapa } = window.solares;
        return Math.round(mapa.queryTerrainElevation(mapa.getCenter()) ?? 0);
      });
    await expect.poll(cota).toBe(1000);
    await expect.poll(() => page.evaluate(() => Math.round(window.solares.altura!))).toBe(9);
    await expect.poll(() => inclinacion(page)).toBeGreaterThan(80);
  });
});

test('con el IGN atascado, las parcelas salen igual', async ({ page }) => {
  await page.route(/idee\.es|ign\.es/, () => {});
  await page.goto('/');
  await expect(page.locator('.numero')).toHaveCount(10);
  await fila(page, MEJOR).click();
  await expect(page.locator('.tramo')).toBeVisible();
});

test('si el IGN no responde, la lista y las parcelas siguen ahí', async ({ page }) => {
  await page.route(/idee\.es|ign\.es/, (ruta) => ruta.abort());
  await page.goto('/');
  await fila(page, MEJOR).click();
  await expect(page.locator('.ficha header .nota')).toBeVisible();
  const { x, y } = await enPantalla(page, MEJOR);
  expect(
    await page.evaluate(
      ([px, py]) => {
        const { mapa } = window.solares;
        const caja = mapa.getContainer().getBoundingClientRect();
        return mapa.queryRenderedFeatures([px - caja.x, py - caja.y], { layers: ['relleno'] }).length;
      },
      [x, y],
    ),
  ).toBe(1);
});
