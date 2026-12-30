import { useEffect, useImperativeHandle, useRef, type Ref } from 'react';
import type { Capa, Contexto, Ficha, Parcela } from '../api.ts';
import { Controlador, type Vista } from '../mapa/controlador.ts';
import { CORTES, RAMPA } from '../mapa/estilo.ts';

export interface Mando {
  baja: () => void;
  sube: () => void;
}

interface Props {
  capa: Capa;
  contexto: Contexto;
  parcelas: Parcela[];
  ficha: Ficha | null;
  senalada: string | null;
  vista: Vista;
  onVista: (vista: Vista) => void;
  onElegir: (referencia: string) => void;
  onSenalar: (referencia: string | null) => void;
  onPisar: (abajo: boolean) => void;
  ref: Ref<Mando>;
}

export function Mapa(p: Props) {
  const caja = useRef<HTMLDivElement>(null);
  const mapa = useRef<Controlador | null>(null);
  const avisos = useRef(p);
  avisos.current = p;

  useEffect(() => {
    const c = new Controlador(caja.current!, avisos.current.capa, avisos.current.contexto, {
      alElegir: (r) => avisos.current.onElegir(r),
      alSenalar: (r) => avisos.current.onSenalar(r),
      alPisar: (a) => avisos.current.onPisar(a),
    });
    mapa.current = c;
    // Para las pruebas del navegador, que miran el mapa por dentro
    (window as unknown as { solares: Controlador }).solares = c;
    return () => c.destruye();
  }, []);

  useEffect(() => mapa.current!.puntua(p.parcelas), [p.parcelas]);
  useEffect(() => mapa.current!.elige(p.ficha), [p.ficha]);
  useEffect(() => mapa.current!.resalta(p.senalada), [p.senalada]);
  useEffect(() => {
    if (mapa.current!.mapa.isStyleLoaded()) mapa.current!.cambiaVista(p.vista);
  }, [p.vista]);
  useImperativeHandle(p.ref, () => ({
    baja: () => mapa.current!.baja(),
    sube: () => mapa.current!.sube(),
  }));

  return (
    <>
      <div ref={caja} className="lienzo" />
      <div className="flota vista" role="group" aria-label="Fondo del mapa">
        {(['plano', 'foto'] as const).map((v) => (
          <button key={v} type="button" aria-pressed={p.vista === v} onClick={() => p.onVista(v)}>
            {v === 'plano' ? 'Plano' : 'Foto aérea'}
          </button>
        ))}
      </div>
      <div className="flota leyenda">
        <b>Nota de la parcela</b>
        <div className="rampa">
          {RAMPA.map((color) => (
            <i key={color} style={{ background: color }} />
          ))}
        </div>
        <div className="cortes">
          {[0, ...CORTES].map((c) => (
            <span key={c}>{c}</span>
          ))}
        </div>
      </div>
    </>
  );
}
