import { cuantas, expect, fila, MEJOR, test } from './comun.ts';

test('en el móvil se filtra en un cajón y la ficha sube desde abajo', async ({ app }) => {
  const antes = await cuantas(app);
  await app.getByRole('button', { name: 'Filtros' }).tap();
  const mando = app.getByRole('slider', { name: 'Tamaño mínimo' });
  await expect(mando).toBeVisible();
  await mando.focus();
  for (let i = 0; i < 4; i++) await mando.press('ArrowRight');
  await expect.poll(() => cuantas(app)).toBeLessThan(antes);
  await app.getByRole('button', { name: /^Ver \d+ parcelas?$/ }).tap();
  await expect(mando).toBeHidden();

  await fila(app, MEJOR).tap();
  const ficha = app.getByRole('complementary', { name: 'Ficha de la parcela' });
  await expect(ficha.locator('header .nota')).toBeInViewport();
  await ficha.getByRole('button', { name: 'Cerrar la ficha' }).tap();
  await expect(ficha).toHaveAttribute('data-abierta', 'no');
});

test('nada se sale por los lados', async ({ app }) => {
  const sobra = () => app.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(await sobra()).toBeLessThanOrEqual(0);
  await fila(app, MEJOR).tap();
  expect(await sobra()).toBeLessThanOrEqual(0);
});

test('las fuentes de los datos están a un toque', async ({ app }) => {
  await app.getByRole('button', { name: 'Cómo se calcula' }).tap();
  for (const fuente of ['Catastro', 'scne.es', 'MITECO', 'OpenStreetMap']) {
    await expect(app.locator('#calculo').getByRole('link', { name: fuente })).toBeInViewport();
  }
});
