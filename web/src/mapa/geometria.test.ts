import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { MultiPolygon } from 'geojson';
import { cortes, escena, filas, plano, suave, type XY } from './geometria.ts';

const cuadrado: XY[] = [[-100, -100], [100, -100], [100, 100], [-100, 100], [-100, -100]];
const hueco: XY[] = [[-40, -40], [40, -40], [40, 40], [-40, 40], [-40, -40]];
const centro = [-2.968, 40.745];

test('el plano local va y vuelve', () => {
  const { aMetros, aGrados } = plano(centro);
  const [x, y] = aMetros(aGrados([350, -120]));
  assert.ok(Math.abs(x - 350) < 1e-6 && Math.abs(y + 120) < 1e-6);
});

test('los cortes salen en pares y de abajo arriba', () => {
  assert.deepEqual(cortes([cuadrado], 0), [-100, 100]);
  assert.deepEqual(cortes([cuadrado, hueco], 0), [-100, -40, 40, 100]);
  assert.deepEqual(cortes([cuadrado], 500), []);
});

test('los paneles quedan dentro, separados del borde y fuera de los huecos', () => {
  const todas = filas([cuadrado, hueco]);
  assert.ok(todas.length > 20);
  for (const [x, desde, hasta] of todas) {
    assert.ok(Math.abs(x) <= 91 && desde >= -91.01 && hasta <= 91.01, `se sale: ${x}`);
    const pisa = Math.abs(x) < 40 && desde < 40 && hasta > -40;
    assert.ok(!pisa, `pisa el hueco: ${x} ${desde} ${hasta}`);
  }
});

test('una tira más estrecha que el retranqueo se queda sin paneles', () => {
  assert.equal(filas([[[0, 0], [12, 0], [12, 400], [0, 400], [0, 0]]]).length, 0);
});

test('la cámara se pone fuera, enfrente de la subestación', () => {
  const { aGrados } = plano(centro);
  const parcela: MultiPolygon = { type: 'MultiPolygon', coordinates: [[cuadrado.map(aGrados)]] };
  const e = escena(parcela, centro, aGrados([0, 3000])); // la subestación está al norte
  assert.ok(Math.abs(e.rumbo) < 1e-6);
  assert.ok(Math.abs(e.sitio[0]) < 1e-6 && Math.abs(e.sitio[1] + 115) < 0.01);
  assert.equal(e.borde.length, 4);
  assert.ok(e.postes.length > 0);
});

test('suave empieza en 0, acaba en 1 y no se sale', () => {
  assert.equal(suave(0.2, 0.8, 0), 0);
  assert.ok(Math.abs(suave(0.2, 0.8, 0.5) - 0.5) < 1e-9);
  assert.equal(suave(0.2, 0.8, 1), 1);
});
