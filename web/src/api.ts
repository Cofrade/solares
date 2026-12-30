// Tipos y llamadas a la API. Aquí no se calcula ninguna nota: llegan hechas.
import type { FeatureCollection, Geometry, LineString, MultiPolygon, Point } from 'geojson';

export type Clave = 'distancia' | 'pendiente' | 'tamano';
export type PorCriterio = Record<Clave, number>;
export const CLAVES: Clave[] = ['distancia', 'pendiente', 'tamano'];

export interface Criterio {
  clave: Clave;
  nombre: string;
  unidad: string;
  peso: number;
  malo: number;
  bueno: number;
  filtro: number;
  pasos: number[];
  menos_es_mejor: boolean;
}

export interface Subestacion {
  id: string;
  nombre: string | null;
  operador: string;
  tension_kv: number;
  centro: Point;
  recinto: Geometry;
}

export interface Contexto {
  criterios: Criterio[];
  municipios: { nombre: string; contorno: MultiPolygon }[];
  subestaciones: Subestacion[];
  cuentas: { estudiadas: number; validas: number; descartes: Record<string, number> };
  datos: { generado: string; catastro: string; pasos: Record<string, number> };
}

export type PropiedadesMapa = PorCriterio & {
  referencia: string;
  descarte?: string;
  x: number;
  y: number;
};
export type Capa = FeatureCollection<MultiPolygon, PropiedadesMapa>;

export interface Parcela extends PorCriterio {
  referencia: string;
  municipio: string;
  poligono: number;
  parcela: number;
  puntos: PorCriterio;
  nota: number;
}

export interface Ficha extends Omit<Parcela, 'puntos' | 'nota'> {
  puntos: PorCriterio | null;
  nota: number | null;
  superficie_ha: number;
  pendiente_p90: number | null;
  uso: string;
  espacio: string | null;
  descarte: string | null;
  bosque: number;
  construido: number;
  agua: number;
  protegido: number;
  ocupado: number;
  subestacion: { nombre: string | null; operador: string; tension_kv: number };
  enlace: LineString;
}

export interface Explicacion {
  texto: string;
  autor: 'ia' | 'plantilla';
}

export interface Busqueda {
  entendido: boolean;
  filtros: PorCriterio;
  pesos: PorCriterio;
  resumen: string;
  autor: 'ia' | 'reglas';
}

async function pide<T>(ruta: string, opciones?: RequestInit): Promise<T> {
  const r = await fetch(`/api/${ruta}`, opciones);
  if (!r.ok) throw new Error(`La API ha respondido ${r.status}`);
  return r.json() as Promise<T>;
}

const enPesos = (pesos: PorCriterio) => CLAVES.map((c) => `peso_${c}=${pesos[c]}`).join('&');

export const pideContexto = () => pide<Contexto>('contexto');
export const pideMapa = () => pide<Capa>('mapa');
export const pideRanking = (filtros: PorCriterio, pesos: PorCriterio, signal: AbortSignal) =>
  pide<{ total: number; parcelas: Parcela[] }>(
    `ranking?${CLAVES.map((c) => `${c}=${filtros[c]}`).join('&')}&${enPesos(pesos)}`,
    { signal },
  );
export const pideFicha = (referencia: string, pesos: PorCriterio, signal: AbortSignal) =>
  pide<Ficha>(`parcelas/${referencia}?${enPesos(pesos)}`, { signal });
export const pideExplicacion = (referencia: string, pesos: PorCriterio, signal: AbortSignal) =>
  pide<Explicacion>(`parcelas/${referencia}/explicacion?${enPesos(pesos)}`, { signal });
export const pideBusqueda = (texto: string, signal: AbortSignal) =>
  pide<Busqueda>('busqueda', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ texto }),
    signal,
  });
