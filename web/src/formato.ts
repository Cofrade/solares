import type { Clave, Criterio, Ficha, Parcela } from './api.ts';

const uno = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const cero = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0 });

export const decimal = (v: number) => uno.format(v);
export const entero = (v: number) => cero.format(v);

/** «0,9 km», «16,6 ha», «132 ha»: con un decimal mientras aporte algo. */
export const medida = (v: number, unidad: string) =>
  `${v >= 100 ? entero(v) : decimal(v)}\u00a0${unidad}`;

/** En los mandos, sin decimal si es redondo: «8 km», «7,5 km». */
export const tope = (v: number, unidad: string) =>
  `${Number.isInteger(v) ? entero(v) : decimal(v)}\u00a0${unidad}`;

export const cuantas = (n: number) => (n === 1 ? '1 parcela' : `${entero(n)} parcelas`);

/** Con espacios que no se parten: el número no se queda solo en otra línea. */
export const titulo = (p: Pick<Parcela | Ficha, 'poligono' | 'parcela'>) =>
  `Polígono\u00a0${p.poligono}, parcela\u00a0${p.parcela}`;

export const CORTOS: Record<Clave, string> = {
  distancia: 'Distancia',
  pendiente: 'Pendiente',
  tamano: 'Tamaño',
};

export const FILTROS: Record<Clave, string> = {
  distancia: 'Distancia máxima a una subestación',
  pendiente: 'Pendiente máxima',
  tamano: 'Tamaño mínimo',
};

export const subestacion = (s: { nombre: string | null; operador: string }) =>
  s.nombre ?? `sin nombre (${s.operador})`;

/** Cuántos puntos gana o pierde un criterio por cada unidad, para explicar la regla. */
export function ritmo(c: Criterio, peso: number): string {
  const porUnidad = decimal(peso / Math.abs(c.bueno - c.malo)).replace(',0', '');
  return c.menos_es_mejor
    ? `${peso} puntos con ${tope(c.bueno, c.unidad)}. Cada ${c.unidad === '%' ? '1\u00a0%' : c.unidad} resta\u00a0${porUnidad}.`
    : `${porUnidad} ${porUnidad === '1' ? 'punto' : 'puntos'} por ${c.unidad}, hasta ${peso}.`;
}
