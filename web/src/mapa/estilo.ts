// El plano: cartografía oficial del IGN dibujada con nuestros colores. No necesita claves.
import mlcontour from 'maplibre-contour';
import {
  addProtocol,
  type ExpressionSpecification,
  type LayerSpecification,
  type StyleSpecification,
} from 'maplibre-gl';
import { FUENTES } from '../fuentes.ts';

export const RAMPA = ['#a1abd8', '#8392cb', '#6074b7', '#43569f', '#17235c'];
export const CORTES = [50, 60, 70, 80];
const TINTA = '#17235c';
const SOL = '#ffc31f';
const LETRA = 'Instrument Sans Variable';

const MDT = 'https://xyz-mdt.idee.es/1.0.0/raster-dem/{z}/{x}/{y}.png';
const PNOA =
  'https://www.ign.es/wmts/pnoa-ma?layer=OI.OrthoimageCoverage&style=default' +
  '&tilematrixset=GoogleMapsCompatible&Service=WMTS&Request=GetTile&Version=1.0.0' +
  '&Format=image/jpeg&TileMatrix={z}&TileCol={x}&TileRow={y}';
export const fotoDe = (z: number, x: number, y: number) =>
  PNOA.replace('{z}', `${z}`).replace('{x}', `${x}`).replace('{y}', `${y}`);

// Las curvas de nivel se calculan en el navegador a partir del relieve
const relieve = new mlcontour.DemSource({ url: MDT, encoding: 'mapbox', maxzoom: 14, id: 'mdt' });
relieve.setupMaplibre({ addProtocol });

const vacia = { type: 'FeatureCollection' as const, features: [] };
const elegida: ExpressionSpecification = ['boolean', ['feature-state', 'elegida'], false];
const senalada: ExpressionSpecification = ['boolean', ['feature-state', 'senalada'], false];
const nota: ExpressionSpecification = ['number', ['feature-state', 'nota'], -1];

function via(id: string, capa: string, color: string, ancho: number): LayerSpecification {
  return {
    id,
    type: 'line',
    source: 'base',
    'source-layer': capa,
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: {
      'line-color': color,
      'line-width': [
        'interpolate',
        ['exponential', 1.6],
        ['zoom'],
        ...[11, ancho * 0.45, 14, ancho, 17, ancho * 4],
      ] as ExpressionSpecification,
    },
  };
}

const CARRETERAS = [
  'carretera_otros_lin',
  'carretera_autonomica_3er_nivel_lin',
  'carretera_autonomica_2do_nivel_lin',
  'carretera_autonomica_1er_nivel_lin',
  'carretera_general_lin',
];

export const estilo: StyleSpecification = {
  version: 8,
  sources: {
    base: {
      type: 'vector',
      tiles: ['https://vt-mapabase.idee.es/1.0.0/mapabase/{z}/{x}/{y}.pbf'],
      maxzoom: 15,
      attribution: `Obra derivada de datos de ${FUENTES.map(
        ({ nombre, url }) => `<a href="${url}" target="_blank" rel="noreferrer">${nombre}</a>`,
      ).join(', ')}`,
    },
    relieve: { type: 'raster-dem', tiles: [relieve.sharedDemProtocolUrl], tileSize: 256, maxzoom: 14 },
    suelo: { type: 'raster-dem', tiles: [relieve.sharedDemProtocolUrl], tileSize: 256, maxzoom: 14 },
    curvas: {
      type: 'vector',
      tiles: [
        relieve.contourProtocolUrl({
          thresholds: { 11: [50, 250], 12: [20, 100], 13: [10, 50] },
          contourLayer: 'curvas',
          elevationKey: 'altura',
          levelKey: 'nivel',
        }),
      ],
      maxzoom: 15,
    },
    foto: { type: 'raster', tiles: [PNOA], tileSize: 256, maxzoom: 20 },
    parcelas: { type: 'geojson', data: vacia },
    limites: { type: 'geojson', data: vacia },
    fuera: { type: 'geojson', data: vacia },
    recintos: { type: 'geojson', data: vacia },
    enlace: { type: 'geojson', data: vacia },
    paneles: { type: 'geojson', data: vacia },
    postes: { type: 'geojson', data: vacia },
    borde: { type: 'geojson', data: vacia },
  },
  layers: [
    { id: 'fondo', type: 'background', paint: { 'background-color': '#f3f4f1' } },
    {
      id: 'bosque',
      type: 'fill',
      source: 'base',
      'source-layer': 'cubierta_vegetal_pol',
      minzoom: 12,
      filter: [
        'in',
        ['get', 'clase'],
        ['literal', ['bosque_coniferas', 'bosque_frondosas', 'bosque_mixto', 'matorral']],
      ],
      paint: { 'fill-color': '#e3e9df' },
    },
    {
      id: 'sombras',
      type: 'hillshade',
      source: 'relieve',
      paint: {
        'hillshade-exaggeration': 0.28,
        'hillshade-shadow-color': '#8b90a3',
        'hillshade-highlight-color': '#ffffff',
        'hillshade-accent-color': '#c9ccd6',
      },
    },
    {
      id: 'curvas',
      type: 'line',
      source: 'curvas',
      'source-layer': 'curvas',
      paint: {
        'line-color': '#c3b89f',
        'line-opacity': 0.8,
        'line-width': ['match', ['get', 'nivel'], 1, 1.2, 0.7],
      },
    },
    via('ríos', 'hidrografia_lin', '#b9cddb', 1.1),
    {
      id: 'pueblos',
      type: 'fill',
      source: 'base',
      'source-layer': 'nucleo_urbano_pol',
      paint: { 'fill-color': '#dcdde2' },
    },
    via('caminos', 'camino_lin', '#dcdee4', 0.9),
    ...CARRETERAS.flatMap((c) => [via(`${c} borde`, c, '#ffffff', 4.4), via(c, c, '#b6bac7', 2.2)]),
    via('autovía borde', 'autovia_lin', '#ffffff', 6.5),
    via('autovía', 'autovia_lin', '#9aa0b3', 3.4),
    {
      id: 'foto',
      type: 'raster',
      source: 'foto',
      layout: { visibility: 'none' },
      paint: {
        'raster-opacity': 0,
        'raster-opacity-transition': { duration: 300 },
        'raster-saturation': -0.25,
        'raster-brightness-max': 0.95,
      },
    },
    {
      id: 'relleno',
      type: 'fill',
      source: 'parcelas',
      paint: {
        'fill-color': ['step', nota, RAMPA[0], ...CORTES.flatMap((c, i) => [c, RAMPA[i + 1]])] as never,
        'fill-opacity': ['case', ['>=', nota, 0], 0.94, 0],
      },
    },
    {
      id: 'mosaico',
      type: 'line',
      source: 'parcelas',
      minzoom: 12,
      paint: {
        'line-color': ['case', ['>=', nota, 0], '#ffffff', '#b9bdc9'],
        'line-width': ['interpolate', ['linear'], ['zoom'], 12, 0.3, 13, 0.8, 15, 1.3],
      },
    },
    { id: 'fuera', type: 'fill', source: 'fuera', paint: { 'fill-color': '#ffffff', 'fill-opacity': 0.62 } },
    {
      id: 'límites',
      type: 'line',
      source: 'limites',
      paint: { 'line-color': '#5b6386', 'line-width': 1.2, 'line-dasharray': [5, 3] },
    },
    { id: 'recintos', type: 'fill', source: 'recintos', paint: { 'fill-color': TINTA } },
    {
      id: 'señalada',
      type: 'line',
      source: 'parcelas',
      layout: { 'line-join': 'round' },
      paint: { 'line-color': TINTA, 'line-width': 2, 'line-opacity': ['case', senalada, 1, 0] },
    },
    {
      id: 'elegida borde',
      type: 'line',
      source: 'parcelas',
      layout: { 'line-join': 'round' },
      paint: { 'line-color': TINTA, 'line-width': 6.5, 'line-opacity': ['case', elegida, 1, 0] },
    },
    {
      id: 'elegida',
      type: 'line',
      source: 'parcelas',
      layout: { 'line-join': 'round' },
      paint: { 'line-color': SOL, 'line-width': 3.5, 'line-opacity': ['case', elegida, 1, 0] },
    },
    {
      id: 'enlace',
      type: 'line',
      source: 'enlace',
      layout: { 'line-cap': 'round' },
      paint: { 'line-color': TINTA, 'line-width': 2.4 },
    },
    ...(
      [
        ['borde', SOL],
        ['postes', '#8f95a8'],
        ['paneles', '#121b46'],
      ] as const
    ).map(
      ([id, color]): LayerSpecification => ({
        id,
        type: 'fill-extrusion',
        source: id,
        paint: {
          'fill-extrusion-color': color,
          'fill-extrusion-base': 0,
          'fill-extrusion-height': 0,
          'fill-extrusion-opacity': 0,
          'fill-extrusion-vertical-gradient': false,
          'fill-extrusion-base-transition': { duration: 700 },
          'fill-extrusion-height-transition': { duration: 700 },
          'fill-extrusion-opacity-transition': { duration: 300 },
        },
      }),
    ),
    {
      id: 'nombres',
      type: 'symbol',
      source: 'base',
      'source-layer': 'nombre_poblacion_construccion_pto',
      filter: [
        'in',
        ['get', 'clase'],
        [
          'literal',
          [
            'capital_municipio',
            'capital_eatim',
            'eatim',
            'entidad_menor_poblacion',
            'nucleo_poblacion',
            'otra_entidad_menor_poblacion',
            'entidad_singular_INE',
          ],
        ],
      ],
      layout: {
        'text-field': ['get', 'nombre'],
        'text-font': [LETRA],
        'text-size': ['match', ['get', 'clase'], 'capital_municipio', 15, 13],
        'text-max-width': 8,
      },
      paint: {
        'text-color': '#4a5170',
        'text-halo-color': 'rgba(255, 255, 255, 0.9)',
        'text-halo-width': 1.6,
      },
    },
  ],
};
