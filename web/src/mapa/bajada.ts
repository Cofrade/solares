// Bajar del cielo hasta la parcela y volver. Usa el relieve y la foto aérea del IGN.
import type { GeoJSONSource, Map as Mapa } from 'maplibre-gl';
import { LngLat } from 'maplibre-gl';
import type { Feature, MultiPolygon, Position } from 'geojson';
import { fotoDe } from './estilo.ts';
import { RAD, type Escena, escena, limita, plano, suave } from './geometria.ts';

const DURA = 4200;
const ALTURA = 9; // metros sobre el suelo al llegar
const CABECEO = 84; // grados: 90 es mirar al horizonte
const CAMPO = [36.87, 52] as const; // ángulo de visión arriba y abajo
const GESTOS = ['dragPan', 'scrollZoom', 'doubleClickZoom', 'touchZoomRotate', 'keyboard'] as const;
/** Capas del plano que abajo estorban. */
const PLANO = [
  ...['relleno', 'mosaico', 'fuera', 'límites', 'recintos', 'señalada', 'elegida borde'],
  ...['enlace', 'nombres'],
];

const quieto = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

export class Bajada {
  private t = 0;
  private sentido: 1 | -1 = 1;
  private cuadro = 0;
  private rumbo: number;
  private cabeceo = CABECEO;
  private suelo = 0;
  private alto = 0;
  private vigila = 0;
  private cerca = false;
  private plantada = false;
  private acabada = false;
  private readonly e: Escena;
  private readonly sitio: LngLat;
  private readonly partida: { centro: Position; zoom: number; altura: number };
  private readonly cortar = new AbortController();
  private readonly mapa: Mapa;
  private readonly alVolver: () => void;

  constructor(
    mapa: Mapa,
    parcela: MultiPolygon,
    centro: Position,
    subestacion: Position,
    alVolver: () => void,
  ) {
    this.mapa = mapa;
    this.alVolver = alVolver;
    this.e = escena(parcela, centro, subestacion);
    this.sitio = LngLat.convert(plano(this.e.centro).aGrados(this.e.sitio));
    this.rumbo = this.e.rumbo;
    const c = mapa.getCenter();
    const zoom = mapa.getZoom();
    const metrosPorPunto = (40_075_016.7 * Math.cos(c.lat * RAD)) / (512 * 2 ** zoom);
    const altura = mapa.getContainer().clientHeight / 2 / Math.tan((CAMPO[0] / 2) * RAD);
    this.partida = { centro: c.toArray(), zoom, altura: altura * metrosPorPunto };
    void this.empieza();
  }

  private async empieza() {
    const { mapa, e } = this;
    this.precarga();
    for (const g of GESTOS) mapa[g].disable();
    mapa.setCenterClampedToGround(false);
    mapa.setTerrain({ source: 'suelo', exaggeration: 1 });
    mapa.setSky({
      'sky-color': '#6fa8dc',
      'horizon-color': '#dfe9f0',
      'fog-color': '#dcdcd2',
      'sky-horizon-blend': 0.75,
      'horizon-fog-blend': 0.55,
      'fog-ground-blend': 0.82,
      'atmosphere-blend': 0,
    });
    const pon = (fuente: string, features: Feature[]) =>
      mapa.getSource<GeoJSONSource>(fuente)?.setData({ type: 'FeatureCollection', features });
    pon('paneles', e.paneles);
    pon('postes', e.postes);
    pon('borde', e.borde);
    this.mira();

    // Se espera un poco al relieve. Si tarda más, la cámara se irá ajustando por el camino
    for (let i = 0; i < 18 && !this.cota(); i++) await new Promise((r) => setTimeout(r, 50));
    if (this.acabada) return;
    this.pisa(Infinity);
    // Con un reloj y no con «idle»: si una sola foto no llega, el mapa no descansa nunca
    this.vigila = window.setInterval(this.asienta, 250);
    mapa.setLayoutProperty('foto', 'visibility', 'visible');
    mapa.setPaintProperty('foto', 'raster-opacity', 1);
    this.capas(false);
    if (quieto()) {
      this.coloca(1);
      this.planta(true);
    } else this.anda();
  }

  /** Metros sobre el mar donde se pone los pies, o 0 si ese trozo de relieve no ha llegado. */
  private cota() {
    return this.mapa.queryTerrainElevation(this.sitio) ?? 0;
  }

  /** Acerca el suelo al que dice el relieve, sin saltos aunque llegue tarde o más fino. */
  private pisa(ms: number) {
    this.suelo += (this.cota() - this.suelo) * (1 - Math.exp(-Math.max(ms, 0) / 150));
  }

  /** Ya abajo, si el relieve acaba de llegar o el mapa ha movido la cámara, se recoloca. */
  private readonly asienta = () => {
    if (this.t < 1) return;
    const girada = Math.abs(this.mapa.getPitch() - this.cabeceo) > 0.5;
    if (!girada && Math.abs(this.cota() - this.suelo) < 0.05) return;
    this.pisa(Infinity);
    this.coloca(1);
  };

  /** Avanza o retrocede por el mismo camino: así se puede dar la vuelta a mitad de bajada. */
  private anda() {
    let antes = performance.now();
    cancelAnimationFrame(this.cuadro);
    const paso = (ahora: number) => {
      const dura = this.sentido > 0 ? DURA : DURA * 0.55;
      this.pisa(ahora - antes);
      this.coloca(limita(this.t + (this.sentido * (ahora - antes)) / dura, 0, 1));
      antes = ahora;
      if (this.sentido > 0 && this.t > 0.52) this.planta(true);
      if (this.sentido < 0 && this.t <= 0) this.termina();
      else if (this.sentido < 0 || this.t < 1) this.cuadro = requestAnimationFrame(paso);
    };
    this.cuadro = requestAnimationFrame(paso);
  }

  /** Pone la cámara en el instante `t` (0 arriba, 1 abajo) con la parcela siempre en el centro. */
  private coloca(t: number) {
    const { mapa, e, partida } = this;
    const { aMetros, aGrados } = plano(e.centro);
    this.t = t;
    mapa.setVerticalFieldOfView(CAMPO[0] + (CAMPO[1] - CAMPO[0]) * suave(0.3, 0.9, t));

    // La altura baja en proporción: se nota la misma velocidad arriba que abajo
    const avance = suave(0, 1, t) ** 1.47;
    const h = partida.altura * (ALTURA / partida.altura) ** avance;
    const cabeceo = this.cabeceo * suave(0.12, 0.88, t) * RAD;
    const rumbo = this.rumbo * suave(0, 0.7, t) * RAD;
    const lejos =
      ((h * Math.tan(Math.min(cabeceo, 1.5))) ** 4 + (e.atras * suave(0.12, 0.55, t)) ** 4) ** 0.25;
    const [px, py] = aMetros(partida.centro);
    const resto = 1 - suave(0, 0.4, t);
    const x = t < 1 ? px * resto - Math.sin(rumbo) * lejos : e.sitio[0];
    const y = t < 1 ? py * resto - Math.cos(rumbo) * lejos : e.sitio[1];

    // Nunca por debajo de una loma: el mapa enderezaría la cámara de golpe
    const loma = mapa.queryTerrainElevation(aGrados([x, y]) as [number, number]) ?? 0;
    const alto = Math.max(this.suelo + h, loma + Math.min(h, 3));
    this.alto = alto;
    const fondo = Math.min(h / Math.max(Math.cos(cabeceo), 1e-3), h * 9);
    const mx = x + Math.sin(rumbo) * Math.sin(cabeceo) * fondo;
    const my = y + Math.cos(rumbo) * Math.sin(cabeceo) * fondo;
    const camara = mapa.calculateCameraOptionsFromTo(
      LngLat.convert(aGrados([x, y])),
      alto,
      LngLat.convert(aGrados([mx, my + 1e-3])),
      alto - Math.cos(cabeceo) * fondo,
    );
    mapa.jumpTo({ ...camara, bearing: rumbo / RAD, pitch: cabeceo / RAD });

    if (h < 260 !== this.cerca) {
      this.cerca = !this.cerca;
      mapa.setLayoutProperty('elegida', 'visibility', this.cerca ? 'none' : 'visible');
    }
  }

  /** Levanta los paneles de ejemplo, o los recoge. */
  private planta(si: boolean) {
    if (this.plantada === si) return;
    this.plantada = si;
    const pon = (capa: string, propiedad: string, valor: number) =>
      this.mapa.setPaintProperty(capa, `fill-extrusion-${propiedad}` as 'fill-extrusion-height', valor);
    pon('postes', 'height', si ? 2.1 : 0);
    pon('paneles', 'base', si ? 2.1 : 0);
    pon('paneles', 'height', si ? 2.28 : 0);
    pon('borde', 'height', si ? 0.3 : 0);
    for (const capa of ['postes', 'paneles', 'borde']) pon(capa, 'opacity', si ? 1 : 0);
  }

  private capas(visibles: boolean) {
    for (const capa of PLANO) {
      this.mapa.setLayoutProperty(capa, 'visibility', visibles ? 'visible' : 'none');
    }
  }

  /** Arrastrar gira la vista desde el mismo sitio, sin mover los pies. */
  private mira() {
    const lienzo = this.mapa.getCanvasContainer();
    const { signal } = this.cortar;
    let agarre: { x: number; y: number; rumbo: number; cabeceo: number } | null = null;
    lienzo.addEventListener(
      'pointerdown',
      (ev) => {
        if (this.t < 1) return;
        lienzo.setPointerCapture(ev.pointerId);
        agarre = { x: ev.clientX, y: ev.clientY, rumbo: this.rumbo, cabeceo: this.cabeceo };
      },
      { signal },
    );
    lienzo.addEventListener(
      'pointermove',
      (ev) => {
        if (!agarre) return;
        this.rumbo = agarre.rumbo - (ev.clientX - agarre.x) * 0.13;
        this.cabeceo = limita(agarre.cabeceo + (ev.clientY - agarre.y) * 0.09, 60, 98);
        this.coloca(1);
      },
      { signal },
    );
    for (const fin of ['pointerup', 'pointercancel'] as const) {
      lienzo.addEventListener(fin, () => (agarre = null), { signal });
    }
  }

  /** Pide por adelantado las fotos de cerca, para que estén al llegar. */
  private precarga() {
    const { aGrados } = plano(this.e.centro);
    const r = this.rumbo * RAD;
    const teselas = new Set<string>();
    for (const [z, paso, n] of [[20, 14, 5], [19, 30, 6], [18, 70, 7], [17, 160, 6]]) {
      for (let k = 0; k < n; k++) {
        for (const lado of [-1, 0, 1]) {
          const [f, l] = [paso * k, lado * paso * (k + 1) * 0.5];
          const [lon, lat] = aGrados([
            this.e.sitio[0] + Math.sin(r) * f + Math.cos(r) * l,
            this.e.sitio[1] + Math.cos(r) * f - Math.sin(r) * l,
          ]);
          const N = 2 ** z;
          const x = Math.floor(((lon + 180) / 360) * N);
          const y = Math.floor(((1 - Math.asinh(Math.tan(lat * RAD)) / Math.PI) / 2) * N);
          teselas.add(fotoDe(z, x, y));
        }
      }
    }
    for (const url of teselas) fetch(url, { signal: this.cortar.signal }).catch(() => {});
  }

  /** Vuelve al mapa por donde vino. */
  sube() {
    this.planta(false);
    if (quieto() || this.t === 0) return this.termina();
    this.sentido = -1;
    this.anda();
  }

  /** Vuelve de golpe: al elegir otra parcela o al cerrar. */
  termina() {
    if (this.acabada) return;
    this.acabada = true;
    const { mapa, partida } = this;
    cancelAnimationFrame(this.cuadro);
    this.cortar.abort();
    clearInterval(this.vigila);
    this.planta(false);
    mapa.setTerrain(null);
    mapa.setSky({
      'sky-color': 'transparent',
      'horizon-color': 'transparent',
      'fog-color': 'transparent',
    });
    mapa.setCenterClampedToGround(true);
    mapa.setVerticalFieldOfView(CAMPO[0]);
    const [lon, lat] = partida.centro;
    mapa.jumpTo({ center: [lon, lat], zoom: partida.zoom, bearing: 0, pitch: 0, elevation: 0 });
    for (const g of GESTOS) mapa[g].enable();
    mapa.touchZoomRotate.disableRotation();
    mapa.keyboard.disableRotation();
    mapa.setLayoutProperty('elegida', 'visibility', 'visible');
    this.capas(true);
    this.alVolver();
  }

  get abajo() {
    return this.t === 1;
  }

  /** Metros de la cámara sobre el suelo que hay ahora mismo debajo. */
  get altura() {
    return this.alto - this.cota();
  }
}
