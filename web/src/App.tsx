import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  type Busqueda,
  type Capa,
  type Clave,
  type Contexto,
  type Ficha as DatosFicha,
  type Parcela,
  pideContexto,
  pideFicha,
  pideMapa,
  pideRanking,
  type PorCriterio,
} from './api.ts';
import { Buscador } from './componentes/Buscador.tsx';
import { Calculo } from './componentes/Calculo.tsx';
import { Ficha } from './componentes/Ficha.tsx';
import { Filtros } from './componentes/Filtros.tsx';
import { Mapa, type Mando } from './componentes/Mapa.tsx';
import { Pesos } from './componentes/Pesos.tsx';
import { Ranking } from './componentes/Ranking.tsx';
import { cuantas, titulo } from './formato.ts';
import type { Vista } from './mapa/controlador.ts';

export function App() {
  const [base, ponBase] = useState<{ contexto: Contexto; capa: Capa } | null>(null);
  const [falla, ponFalla] = useState(false);
  useEffect(() => {
    Promise.all([pideContexto(), pideMapa()]).then(
      ([contexto, capa]) => ponBase({ contexto, capa }),
      (e: unknown) => {
        console.error(e);
        ponFalla(true);
      },
    );
  }, []);
  if (falla) {
    return (
      <p className="portada">
        No se puede leer la base de datos. Comprueba que <code>docker compose up</code> ha terminado
        de arrancar y recarga la página.
      </p>
    );
  }
  return base ? <Solares {...base} /> : <p className="portada">Cargando las parcelas</p>;
}

type Criterios = { filtros: PorCriterio; pesos: PorCriterio };

function Solares({ contexto, capa }: { contexto: Contexto; capa: Capa }) {
  const { criterios } = contexto;
  const deSerie = useMemo<Criterios>(
    () => ({
      filtros: Object.fromEntries(criterios.map((c) => [c.clave, c.filtro])) as PorCriterio,
      pesos: Object.fromEntries(criterios.map((c) => [c.clave, c.peso])) as PorCriterio,
    }),
    [criterios],
  );
  const [{ filtros, pesos }, ponCriterios] = useState(deSerie);
  const previos = useRef(deSerie);
  const [parcelas, ponParcelas] = useState<Parcela[]>([]);
  const [referencia, ponReferencia] = useState<string | null>(null);
  const [ficha, ponFicha] = useState<DatosFicha | null>(null);
  const [senalada, ponSenalada] = useState<string | null>(null);
  const [vista, ponVista] = useState<Vista>('plano');
  const [abajo, ponAbajo] = useState(false);
  const [conFiltros, ponConFiltros] = useState(false);
  const mapa = useRef<Mando>(null);

  useEffect(() => {
    const cortar = new AbortController();
    pideRanking(filtros, pesos, cortar.signal).then(
      (r) => ponParcelas(r.parcelas),
      (e: unknown) => cortar.signal.aborted || console.error(e),
    );
    return () => cortar.abort();
  }, [filtros, pesos]);

  useEffect(() => {
    if (!referencia) return ponFicha(null);
    const cortar = new AbortController();
    pideFicha(referencia, pesos, cortar.signal).then(
      ponFicha,
      (e: unknown) => cortar.signal.aborted || console.error(e),
    );
    return () => cortar.abort();
  }, [referencia, pesos]);

  // Desde el mapa se puede elegir una que en la lista queda lejos: se lleva hasta ella
  const elige = useCallback((r: string) => {
    ponReferencia(r);
    document
      .querySelector(`[data-referencia="${r}"]`)
      ?.scrollIntoView({ block: 'nearest', behavior: 'instant' });
  }, []);
  const filtra = useCallback(
    (clave: Clave, valor: number) =>
      ponCriterios((c) => ({ ...c, filtros: { ...c.filtros, [clave]: valor } })),
    [],
  );
  const pesa = useCallback((p: PorCriterio) => ponCriterios((c) => ({ ...c, pesos: p })), []);
  const aplica = useCallback(
    (b: Busqueda) =>
      ponCriterios((c) => {
        previos.current = c;
        return { filtros: b.filtros, pesos: b.pesos };
      }),
    [],
  );

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || document.querySelector(':popover-open')) return;
      if (abajo) mapa.current?.sube();
      else ponReferencia(null);
    };
    addEventListener('keydown', tecla);
    return () => removeEventListener('keydown', tecla);
  }, [abajo]);

  const puesto = ficha ? parcelas.findIndex((p) => p.referencia === ficha.referencia) + 1 : 0;
  const cambiados = criterios.some((c) => pesos[c.clave] !== c.peso);
  const clases = [abajo && 'a-pie', conFiltros && 'con-filtros'].filter(Boolean).join(' ');

  return (
    <div className={`app ${clases}`}>
      <header className="cabecera">
        <div className="marca">
          <div className="nombre-app">
            <h1>Solares</h1>
            <p>{contexto.municipios.map((m) => m.nombre).join(' y ')}, Guadalajara</p>
          </div>
          <Buscador
            onResultado={aplica}
            onDeshacer={() => ponCriterios(previos.current)}
          />
          <button type="button" className="abrir-filtros" onClick={() => ponConFiltros(true)}>
            Filtros
          </button>
        </div>
        <Filtros
          criterios={criterios}
          capa={capa}
          valores={filtros}
          total={parcelas.length}
          onCambio={filtra}
          onListo={() => ponConFiltros(false)}
        />
      </header>
      <main>
        <section
          className="ranking"
          aria-label="Ranking de parcelas"
          style={
            {
              '--pesos': criterios.map((c) => `minmax(2.9rem, ${pesos[c.clave]}fr)`).join(' '),
            } as React.CSSProperties
          }
        >
          <i className="asa" />
          <div className="resumen">
            <h2 aria-live="polite">{parcelas.length ? cuantas(parcelas.length) : 'Ninguna'}</h2>
            <div>
              {cambiados && (
                <button type="button" className="enlace" onClick={() => pesa(deSerie.pesos)}>
                  Pesos de partida
                </button>
              )}
              <button type="button" className="enlace" popoverTarget="calculo">
                Cómo se calcula
              </button>
            </div>
          </div>
          <Pesos pesos={pesos} onCambio={pesa} />
          <Ranking
            parcelas={parcelas}
            pesos={pesos}
            elegida={referencia}
            senalada={senalada}
            onElegir={ponReferencia}
            onSenalar={ponSenalada}
          />
        </section>
        <section className="mapa" aria-label="Mapa">
          <Mapa
            ref={mapa}
            capa={capa}
            contexto={contexto}
            parcelas={parcelas}
            ficha={ficha}
            senalada={senalada}
            vista={vista}
            onVista={ponVista}
            onElegir={elige}
            onSenalar={ponSenalada}
            onPisar={ponAbajo}
          />
          <Ficha
            ficha={ficha}
            pesos={pesos}
            puesto={puesto || null}
            total={parcelas.length}
            onCerrar={() => ponReferencia(null)}
            onBajar={() => mapa.current?.baja()}
          />
          <div className="flota pie">
            <p>
              <b>{ficha && titulo(ficha)}</b>
              <span>Arrastra para mirar alrededor. Los paneles son un ejemplo.</span>
            </p>
            <button type="button" className="boton" onClick={() => mapa.current?.sube()}>
              Volver al mapa
            </button>
          </div>
        </section>
      </main>
      <Calculo contexto={contexto} pesos={pesos} />
    </div>
  );
}
