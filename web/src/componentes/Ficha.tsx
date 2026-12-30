import { useEffect, useRef, useState } from 'react';
import {
  CLAVES,
  type Clave,
  type Explicacion,
  type Ficha as Datos,
  type PorCriterio,
  pideExplicacion,
} from '../api.ts';
import { entero, medida, subestacion, titulo } from '../formato.ts';
import { Barra } from './Ranking.tsx';

const NOMBRES: Record<Clave, [string, string]> = {
  distancia: ['Distancia a la subestación', 'km'],
  pendiente: ['Pendiente media', '%'],
  tamano: ['Tamaño aprovechable', 'ha'],
};
const ESTORBOS = [
  ['protegido', 'zona protegida'],
  ['bosque', 'bosque'],
  ['ocupado', 'instalaciones eléctricas'],
  ['construido', 'suelo construido'],
  ['agua', 'agua'],
] as const;

interface Props {
  ficha: Datos | null;
  pesos: PorCriterio;
  puesto: number | null;
  total: number;
  onCerrar: () => void;
  onBajar: () => void;
}

export function Ficha(p: Props) {
  // Al cerrar se sigue pintando la última, para que se vaya con su contenido y no vacía
  const ultima = useRef(p.ficha);
  if (p.ficha) ultima.current = p.ficha;
  const q = ultima.current;
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    // Con llaves: en Chrome `scrollTo` devuelve una promesa y React la tomaría por la limpieza
    panel.current?.scrollTo(0, 0);
  }, [p.ficha?.referencia]);

  return (
    <aside
      ref={panel}
      className="flota ficha"
      data-abierta={p.ficha ? 'si' : 'no'}
      aria-label="Ficha de la parcela"
    >
      {q && (
        <>
          <i className="asa" />
          <button type="button" className="cerrar" aria-label="Cerrar la ficha" onClick={p.onCerrar}>
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
              <path d="M2 2l10 10M12 2L2 12" />
            </svg>
          </button>
          {q.nota === null || !q.puntos ? <Descartada q={q} /> : <Puntuada {...p} q={q} />}
        </>
      )}
    </aside>
  );
}

function Puntuada({ q, pesos, puesto, total, onBajar }: Props & { q: Datos }) {
  const restan = ESTORBOS.filter(([clave]) => q[clave] >= 1);
  return (
    <>
      <header>
        <div>
          <h2>{titulo(q)}</h2>
          <p>
            {q.municipio}
            {puesto ? `, puesto ${entero(puesto)} de ${entero(total)}` : ', fuera de los filtros'}
          </p>
        </div>
        <span className="nota" aria-label={`Nota ${q.nota} de 100`}>
          {q.nota}
        </span>
      </header>
      <div
        className="reparto"
        aria-hidden="true"
        style={{ gridTemplateColumns: CLAVES.map((c) => `minmax(0, ${pesos[c]}fr)`).join(' ') }}
      >
        {CLAVES.map((c) => (
          <Barra key={c} puntos={q.puntos![c]} de={pesos[c]} />
        ))}
      </div>
      <dl className="cuentas">
        {CLAVES.map((c) => (
          <div key={c}>
            <dt>{NOMBRES[c][0]}</dt>
            <dd>{medida(q[c], NOMBRES[c][1])}</dd>
            <dd>
              <strong>{q.puntos![c]}</strong> de {pesos[c]}
            </dd>
          </div>
        ))}
      </dl>
      <Motivo q={q} pesos={pesos} arriba={puesto !== null && puesto <= 10} />
      <dl className="datos">
        <dt>Uso del suelo</dt>
        <dd>{q.uso}</dd>
        <dt>Subestación</dt>
        <dd>
          {subestacion(q.subestacion)}, {q.subestacion.tension_kv} kV
        </dd>
        {restan.length > 0 && (
          <>
            <dt>No se aprovecha</dt>
            <dd>{restan.map(([clave, nombre]) => `${entero(q[clave])} % de ${nombre}`).join(', ')}</dd>
          </>
        )}
        <dt>Referencia</dt>
        <dd>{q.referencia}</dd>
      </dl>
      <button type="button" className="boton" onClick={onBajar}>
        Bajar a la parcela
      </button>
      <EnCatastro referencia={q.referencia} />
      <p className="aviso">
        La distancia es en línea recta y no indica si hay capacidad para conectarse.
      </p>
    </>
  );
}

function Descartada({ q }: { q: Datos }) {
  return (
    <>
      <header>
        <div>
          <h2>{titulo(q)}</h2>
          <p>{q.municipio}, descartada</p>
        </div>
      </header>
      <div className="motivo">
        <h3>Por qué no se puntúa</h3>
        <p>
          Se aprovecharían {medida(q.tamano, 'ha')} de {medida(q.superficie_ha, 'ha')}. Se descarta
          cuando queda menos de la mitad o menos de una hectárea.
        </p>
      </div>
      <dl className="datos">
        <dt>Motivo principal</dt>
        <dd>{q.descarte}</dd>
        {ESTORBOS.filter(([clave]) => q[clave] >= 1).map(([clave, nombre]) => (
          <div key={clave}>
            <dt>{nombre[0].toUpperCase() + nombre.slice(1)}</dt>
            <dd>{entero(q[clave])} %</dd>
          </div>
        ))}
        {q.espacio && (
          <>
            <dt>Espacio</dt>
            <dd>{q.espacio}</dd>
          </>
        )}
        <dt>Referencia</dt>
        <dd>{q.referencia}</dd>
      </dl>
      <EnCatastro referencia={q.referencia} />
    </>
  );
}

function EnCatastro({ referencia }: { referencia: string }) {
  const [provincia, municipio] = [referencia.slice(0, 2), Number(referencia.slice(2, 5))];
  return (
    <a
      className="enlace catastro"
      target="_blank"
      rel="noreferrer"
      href={`https://www1.sedecatastro.gob.es/CYCBienInmueble/OVCConCiud.aspx?del=${provincia}&mun=${municipio}&RefC=${referencia}`}
    >
      Ver en el Catastro
    </a>
  );
}

function Motivo({ q, pesos, arriba }: { q: Datos; pesos: PorCriterio; arriba: boolean }) {
  const [explicacion, pon] = useState<Explicacion | null>(null);
  const [falla, ponFalla] = useState(false);
  useEffect(() => {
    const cortar = new AbortController();
    pon(null);
    ponFalla(false);
    // Se espera un momento: al mover los pesos no hace falta una explicación por cada paso
    const espera = setTimeout(() => {
      pideExplicacion(q.referencia, pesos, cortar.signal).then(pon, (e: unknown) => {
        if (!cortar.signal.aborted) {
          console.error(e);
          ponFalla(true);
        }
      });
    }, 250);
    return () => {
      clearTimeout(espera);
      cortar.abort();
    };
  }, [q.referencia, pesos]);

  return (
    <div className="motivo" aria-live="polite" aria-busy={!explicacion && !falla}>
      <h3>{arriba ? 'Por qué sale tan arriba' : 'Por qué tiene esta nota'}</h3>
      {explicacion && (
        <>
          <p>{explicacion.texto}</p>
          <p className="firma">
            {explicacion.autor === 'ia'
              ? 'Texto escrito por IA con los datos de esta ficha.'
              : 'Texto automático con los datos de esta ficha.'}
          </p>
        </>
      )}
      {falla && <p>La explicación no ha llegado. Los datos de arriba son correctos.</p>}
      {!explicacion && !falla && (
        <div className="espera" aria-label="Escribiendo la explicación">
          <i />
          <i />
          <i />
        </div>
      )}
    </div>
  );
}
