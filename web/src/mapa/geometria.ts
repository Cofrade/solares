// Geometría en metros para la vista a pie de parcela. Sin mapa de por medio, para poder probarla.
import type { Feature, MultiPolygon, Polygon, Position } from 'geojson';

export type XY = [number, number];
type Anillo = XY[];

export const RAD = Math.PI / 180;
export const limita = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

/** De 0 a 1 entre `a` y `b`, arrancando y frenando con suavidad. */
export function suave(a: number, b: number, t: number): number {
  const x = limita((t - a) / (b - a), 0, 1);
  return x * x * (3 - 2 * x);
}

/** Plano local en metros alrededor de un punto. En unos kilómetros el error no se aprecia. */
export function plano([lon, lat]: Position) {
  const kx = 111_320 * Math.cos(lat * RAD);
  const ky = 111_132;
  return {
    aMetros: ([x, y]: Position): XY => [(x - lon) * kx, (y - lat) * ky],
    aGrados: ([x, y]: XY): XY => [lon + x / kx, lat + y / ky],
  };
}

/** Alturas a las que la vertical `x` corta los bordes, de abajo arriba: van en pares dentro-fuera. */
export function cortes(anillos: Anillo[], x: number): number[] {
  const salida: number[] = [];
  for (const anillo of anillos) {
    for (let i = 1; i < anillo.length; i++) {
      const [ax, ay] = anillo[i - 1];
      const [bx, by] = anillo[i];
      if (ax > x !== bx > x) salida.push(ay + ((x - ax) * (by - ay)) / (bx - ax));
    }
  }
  return salida.sort((a, b) => a - b);
}

const FILA = 10; // metros entre filas de seguidores
const ANCHO = 4.6; // dos módulos en vertical
const TRAMO = 46; // largo de cada seguidor
const PASILLO = 4;
const RETRANQUEO = 9; // distancia al borde de la parcela
const MAXIMO = 4000;

/**
 * Seguidores de ejemplo: filas de norte a sur, separadas del borde y partidas en tramos.
 * Devuelve [x, y desde, y hasta] de cada uno, en metros.
 */
export function filas(anillos: Anillo[]): [number, number, number][] {
  const xs = anillos.flat().map(([x]) => x);
  const salida: [number, number, number][] = [];
  for (let x = Math.ceil(Math.min(...xs) / FILA) * FILA; x < Math.max(...xs); x += FILA) {
    // Se mira también a los lados, para que un borde en diagonal no corte una esquina
    const lados = [x - RETRANQUEO, x, x + RETRANQUEO].map((v) => cortes(anillos, v));
    const par = lados[1].length;
    if (par === 0 || lados.some((l) => l.length !== par)) continue;
    for (let i = 0; i < par; i += 2) {
      const desde = Math.max(...lados.map((l) => l[i])) + RETRANQUEO;
      const hasta = Math.min(...lados.map((l) => l[i + 1])) - RETRANQUEO;
      for (let y = desde; y + 14 < hasta; y += TRAMO + PASILLO) {
        salida.push([x, y, Math.min(y + TRAMO, hasta)]);
        if (salida.length >= MAXIMO) return salida;
      }
    }
  }
  return salida;
}

export interface Escena {
  centro: Position;
  /** Donde se pone la cámara, en metros desde el centro. */
  sitio: XY;
  /** Metros que hay que echarse atrás para estar fuera de la parcela. */
  atras: number;
  /** Hacia dónde se mira, en grados desde el norte. */
  rumbo: number;
  paneles: Feature<Polygon>[];
  postes: Feature<Polygon>[];
  borde: Feature<Polygon>[];
}

/** Prepara la vista: fuera de la parcela, por el lado contrario a la subestación y mirándola. */
export function escena(parcela: MultiPolygon, centro: Position, destino: Position): Escena {
  const { aMetros, aGrados } = plano(centro);
  const anillos = parcela.coordinates.flat().map((a) => a.map(aMetros));
  const [dx, dy] = aMetros(destino);
  const lejos = Math.hypot(dx, dy) || 1;
  const [ux, uy] = [dx / lejos, dy / lejos];

  const girados = anillos.map((a) => a.map(([x, y]): XY => [x * uy - y * ux, x * ux + y * uy]));
  const atras = Math.abs(cortes(girados, 0)[0] ?? 120) + 15;
  const sitio: XY = [-ux * atras, -uy * atras];

  const caja = (x0: number, y0: number, x1: number, y1: number): Feature<Polygon> => ({
    type: 'Feature',
    properties: {},
    geometry: {
      type: 'Polygon',
      coordinates: [([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]] as XY[]).map(aGrados)],
    },
  });

  const seguidores = filas(anillos);
  const paneles = seguidores.map(([x, y0, y1]) => caja(x - ANCHO / 2, y0, x + ANCHO / 2, y1));
  const postes: Feature<Polygon>[] = [];
  for (const [x, y0, y1] of seguidores) {
    // Solo los cercanos: de lejos no se ven y serían miles
    for (let y = y0 + 3; y < y1; y += 8) {
      if (Math.hypot(x - sitio[0], y - sitio[1]) < 180) {
        postes.push(caja(x - 0.12, y - 0.12, x + 0.12, y + 0.12));
      }
    }
  }

  const borde: Feature<Polygon>[] = [];
  for (const anillo of anillos) {
    for (let i = 1; i < anillo.length; i++) {
      const [ax, ay] = anillo[i - 1];
      const [bx, by] = anillo[i];
      const largo = Math.hypot(bx - ax, by - ay) || 1;
      const [nx, ny] = [(-(by - ay) / largo) * 0.16, ((bx - ax) / largo) * 0.16];
      borde.push({
        type: 'Feature',
        properties: {},
        geometry: {
          type: 'Polygon',
          coordinates: [
            (
              [
                [ax + nx, ay + ny],
                [bx + nx, by + ny],
                [bx - nx, by - ny],
                [ax - nx, ay - ny],
                [ax + nx, ay + ny],
              ] as XY[]
            ).map(aGrados),
          ],
        },
      });
    }
  }
  return { centro, sitio, atras, rumbo: Math.atan2(ux, uy) / RAD, paneles, postes, borde };
}
