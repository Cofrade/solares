// Todo lo que se le pide al mapa, sin React de por medio.
import {
  AttributionControl,
  type GeoJSONSource,
  LngLatBounds,
  type LngLatLike,
  Map as Mapa,
  Marker,
  ScaleControl,
  setWorkerUrl,
} from 'maplibre-gl';
import urlTrabajador from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import type { Feature, LineString, MultiPolygon, Position } from 'geojson';
import type { Capa, Contexto, Ficha, Parcela, PropiedadesMapa } from '../api.ts';
import { medida, subestacion } from '../formato.ts';
import { Bajada } from './bajada.ts';
import { estilo } from './estilo.ts';

setWorkerUrl(urlTrabajador);

export type Vista = 'plano' | 'foto';

interface Avisos {
  alElegir: (referencia: string) => void;
  alSenalar: (referencia: string | null) => void;
  alPisar: (abajo: boolean) => void;
}

const RAYO =
  '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11"/><path d="M13.2 5.5 8 13h3.4l-.7 5.5L16 11h-3.5z"/></svg>';
const coleccion = (features: Feature[]) => ({ type: 'FeatureCollection' as const, features });
const contornoDe = (geometry: Feature['geometry']): Feature => ({
  type: 'Feature',
  properties: {},
  geometry,
});
const quieto = matchMedia('(prefers-reduced-motion: reduce)');
const estrecha = matchMedia('(max-width: 760px)');

export class Controlador {
  readonly mapa: Mapa;
  private readonly parcelas = new Map<string, Feature<MultiPolygon, PropiedadesMapa>>();
  private readonly porId = new Map<number, string>();
  private readonly centros: Map<string, { marca: Marker; texto: HTMLElement; tension: string }>;
  private readonly contexto: Contexto;
  private readonly avisos: Avisos;
  private numeros: Marker[] = [];
  private etiqueta: Marker | null = null;
  private puntuadas: Parcela[] = [];
  private elegida: Ficha | null = null;
  private senalada: number | null = null;
  private vista: Vista = 'plano';
  private bajada: Bajada | null = null;
  private encuadrado = false;
  private listo = false;

  constructor(contenedor: HTMLElement, capa: Capa, contexto: Contexto, avisos: Avisos) {
    this.contexto = contexto;
    this.avisos = avisos;
    for (const f of capa.features) {
      this.parcelas.set(f.properties.referencia, f);
      this.porId.set(f.id as number, f.properties.referencia);
    }
    const mapa = new Mapa({
      container: contenedor,
      style: estilo,
      center: [-2.94, 40.74],
      zoom: 11,
      minZoom: 9,
      maxZoom: 24,
      maxPitch: 100,
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
      fadeDuration: 0,
      attributionControl: false,
      locale: { 'ScaleControl.Meters': 'm', 'ScaleControl.Kilometers': 'km' },
    });
    this.mapa = mapa;
    mapa.touchZoomRotate.disableRotation();
    mapa.keyboard.disableRotation();
    mapa.addControl(new AttributionControl({ compact: estrecha.matches }));
    mapa.addControl(new ScaleControl({ maxWidth: 110 }), 'bottom-right');
    this.centros = new Map(contexto.subestaciones.map((s) => [s.id, this.senala(s)]));

    // En cuanto hay estilo: con «load» las parcelas esperarían a que el IGN lo enviase todo
    mapa.once('style.load', () => {
      const pon = (fuente: string, features: Feature[]) =>
        mapa.getSource<GeoJSONSource>(fuente)?.setData(coleccion(features));
      mapa.getSource<GeoJSONSource>('parcelas')?.setData(capa);
      const contornos = contexto.municipios.map((m) => m.contorno);
      pon('limites', contornos.map(contornoDe));
      // Un rectángulo enorme con los municipios como agujeros: aclara todo lo de fuera
      const mundo: Position[] = [[-12, 34], [6, 34], [6, 46], [-12, 46], [-12, 34]];
      const huecos = contornos.flatMap((c) => c.coordinates.map((p) => p[0]));
      pon('fuera', [contornoDe({ type: 'Polygon', coordinates: [mundo, ...huecos] })]);
      pon('recintos', contexto.subestaciones.map((s) => contornoDe(s.recinto)));
      this.listo = true;
      this.pinta();
    });

    mapa.on('mousemove', 'relleno', (e) => {
      const f = e.features?.find((x) => mapa.getFeatureState({ source: 'parcelas', id: x.id }).nota >= 0);
      mapa.getCanvas().style.cursor = e.features?.length ? 'pointer' : '';
      avisos.alSenalar(f ? (this.porId.get(f.id as number) ?? null) : null);
    });
    mapa.on('mouseleave', 'relleno', () => {
      mapa.getCanvas().style.cursor = '';
      avisos.alSenalar(null);
    });
    mapa.on('click', 'relleno', (e) => {
      const referencia = this.porId.get(e.features?.[0]?.id as number);
      if (!referencia || this.bajada) return;
      // La primera vez se elige; si ya estaba elegida, se baja a verla
      if (referencia === this.elegida?.referencia && this.elegida.nota !== null) this.baja();
      else avisos.alElegir(referencia);
    });
  }

  private marca(html: string, clase: string, sitio: LngLatLike, opciones = {}) {
    const element = document.createElement('div');
    element.className = clase;
    element.innerHTML = html;
    return new Marker({ element, opacityWhenCovered: '1', ...opciones })
      .setLngLat(sitio)
      .addTo(this.mapa);
  }

  private senala(s: Contexto['subestaciones'][number]) {
    const marca = this.marca(`${RAYO}<span><b></b><small></small></span>`, 'subestacion', s.centro.coordinates as LngLatLike, {
      anchor: 'top',
      offset: [0, -12],
    });
    const el = marca.getElement();
    el.querySelector('b')!.textContent = subestacion(s);
    const texto = el.querySelector('small')!;
    const tension = `Subestación de ${s.tension_kv}\u00a0kV`;
    texto.textContent = tension;
    return { marca, texto, tension };
  }

  puntua(parcelas: Parcela[]) {
    this.puntuadas = parcelas;
    this.pinta();
  }

  private pinta() {
    if (!this.listo) return;
    const { mapa } = this;
    const notas = new Map(this.puntuadas.map((p) => [p.referencia, p.nota]));
    for (const [referencia, f] of this.parcelas) {
      mapa.setFeatureState(
        { source: 'parcelas', id: f.id },
        { nota: notas.get(referencia) ?? -1 },
      );
    }
    this.numera();
    if (!this.encuadrado && this.puntuadas.length) {
      this.encuadrado = true;
      this.encuadra(this.puntuadas.slice(0, 10).map((p) => p.referencia), [], {
        maxZoom: 13.7,
        duration: 0,
      });
    }
  }

  /** El puesto de las diez primeras, encima de cada una: es lo que las une con la lista. */
  private numera() {
    for (const n of this.numeros) n.remove();
    const mia = this.elegida?.referencia;
    this.numeros = this.puntuadas.flatMap((p, i) => {
      if (i >= 10 && p.referencia !== mia) return [];
      const f = this.parcelas.get(p.referencia)!;
      const clase = p.referencia === mia ? 'numero elegido' : 'numero';
      return [this.marca(`${i + 1}`, clase, [f.properties.x, f.properties.y])];
    });
  }

  elige(ficha: Ficha | null) {
    this.bajada?.termina();
    const antes = this.elegida && this.parcelas.get(this.elegida.referencia);
    if (antes) this.mapa.setFeatureState({ source: 'parcelas', id: antes.id }, { elegida: false });
    const otra = ficha?.referencia !== this.elegida?.referencia;
    this.elegida = ficha;
    this.etiqueta?.remove();
    this.etiqueta = null;
    const f = ficha && this.parcelas.get(ficha.referencia);
    if (f) this.mapa.setFeatureState({ source: 'parcelas', id: f.id }, { elegida: true });
    this.numera();

    const conEnlace = ficha && ficha.nota !== null && ficha.distancia > 0.05;
    this.mapa
      .getSource<GeoJSONSource>('enlace')
      ?.setData(coleccion(conEnlace ? [contornoDe(ficha.enlace)] : []));
    if (conEnlace) {
      const [a, b] = ficha.enlace.coordinates;
      // En el móvil, más cerca de la parcela: en medio choca con el rótulo de la subestación
      const k = estrecha.matches ? 0.68 : 0.5;
      this.etiqueta = this.marca(medida(ficha.distancia, 'km'), 'tramo', [
        a[0] * k + b[0] * (1 - k),
        a[1] * k + b[1] * (1 - k),
      ]);
    }
    if (ficha && otra) this.encuadra([ficha.referencia], [ficha.enlace], { conFicha: true });
  }

  private encuadra(
    referencias: string[],
    lineas: LineString[],
    { conFicha = false, maxZoom = 14.6, duration = 700 } = {},
  ) {
    const caja = new LngLatBounds();
    for (const r of referencias) {
      for (const c of this.parcelas.get(r)!.geometry.coordinates.flat(2)) caja.extend(c as [number, number]);
    }
    for (const l of lineas) for (const c of l.coordinates) caja.extend(c as [number, number]);
    const alto = this.mapa.getContainer().clientHeight;
    const movil = { top: 92, bottom: alto * (conFicha ? 0.62 : 0.5) + 26, left: 124, right: 30 };
    const normal = { top: 110, bottom: 110, left: 118, right: conFicha ? 424 : 118 };
    this.mapa.fitBounds(caja, {
      padding: estrecha.matches ? movil : normal,
      maxZoom,
      duration: quieto.matches ? 0 : duration,
      easing: (t) => 1 - (1 - t) ** 4,
    });
  }

  resalta(referencia: string | null) {
    if (this.senalada !== null) {
      this.mapa.setFeatureState({ source: 'parcelas', id: this.senalada }, { senalada: false });
    }
    this.senalada = (referencia && (this.parcelas.get(referencia)?.id as number)) || null;
    if (this.senalada !== null) {
      this.mapa.setFeatureState({ source: 'parcelas', id: this.senalada }, { senalada: true });
    }
  }

  cambiaVista(vista: Vista) {
    this.vista = vista;
    const { mapa } = this;
    const foto = vista === 'foto';
    if (foto) mapa.setLayoutProperty('foto', 'visibility', 'visible');
    else {
      // Se quita cuando ya no se ve, para no seguir descargándola
      setTimeout(() => {
        if (this.vista === 'plano' && !this.bajada) mapa.setLayoutProperty('foto', 'visibility', 'none');
      }, 350);
    }
    mapa.setPaintProperty('foto', 'raster-opacity', foto ? 1 : 0);
    mapa.setPaintProperty('relleno', 'fill-opacity', [
      'case',
      // En la foto, la elegida se deja ver: para eso se pide
      ['all', foto, ['boolean', ['feature-state', 'elegida'], false]],
      0,
      ['>=', ['number', ['feature-state', 'nota'], -1], 0],
      foto ? 0.62 : 0.94,
      0,
    ]);
    mapa.setPaintProperty('fuera', 'fill-opacity', foto ? 0.45 : 0.62);
  }

  baja() {
    const f = this.elegida && this.parcelas.get(this.elegida.referencia);
    if (!f || !this.elegida || this.bajada) return;
    const mia = this.contexto.subestaciones.find(
      (s) =>
        s.nombre === this.elegida!.subestacion.nombre &&
        s.tension_kv === this.elegida!.subestacion.tension_kv,
    )!;
    for (const [id, { marca, texto, tension }] of this.centros) {
      marca.getElement().hidden = id !== mia.id;
      if (id === mia.id) texto.textContent = `${tension}, a ${medida(this.elegida.distancia, 'km')}`;
    }
    this.avisos.alPisar(true);
    this.bajada = new Bajada(
      this.mapa,
      f.geometry,
      [f.properties.x, f.properties.y],
      mia.centro.coordinates,
      () => {
        this.bajada = null;
        for (const { marca, texto, tension } of this.centros.values()) {
          marca.getElement().hidden = false;
          texto.textContent = tension;
        }
        this.cambiaVista(this.vista);
        this.avisos.alPisar(false);
      },
    );
  }

  sube() {
    this.bajada?.sube();
  }

  get abajo() {
    return this.bajada?.abajo ?? false;
  }

  get altura() {
    return this.bajada?.altura ?? null;
  }

  destruye() {
    this.bajada?.termina();
    this.mapa.remove();
  }
}
