// La cabecera de la lista es también el mando de los pesos: cada columna mide lo que cuenta.
import { useRef, type KeyboardEvent, type PointerEvent } from 'react';
import { CLAVES, type PorCriterio } from '../api.ts';
import { CORTOS } from '../formato.ts';

interface Props {
  pesos: PorCriterio;
  onCambio: (pesos: PorCriterio) => void;
}

export function Pesos({ pesos, onCambio }: Props) {
  const fila = useRef<HTMLDivElement>(null);
  const agarre = useRef<{ x: number; pesos: PorCriterio; porPunto: number } | null>(null);

  /** Pasa puntos de un criterio al de al lado. La suma no cambia. */
  const mueve = (i: number, base: PorCriterio, puntos: number) => {
    const [a, b] = [CLAVES[i], CLAVES[i + 1]];
    const juntos = base[a] + base[b];
    const izquierda = Math.max(0, Math.min(juntos, Math.round(base[a] + puntos)));
    if (izquierda !== pesos[a]) onCambio({ ...base, [a]: izquierda, [b]: juntos - izquierda });
  };

  const agarra = (e: PointerEvent<HTMLElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    const columnas = fila.current!.querySelectorAll<HTMLElement>('.columna');
    const ancho = [...columnas].reduce((suma, c) => suma + c.offsetWidth, 0);
    agarre.current = { x: e.clientX, pesos, porPunto: ancho / 100 };
  };

  const tecla = (i: number, e: KeyboardEvent) => {
    const paso = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key];
    if (!paso) return;
    e.preventDefault();
    mueve(i, pesos, e.shiftKey ? paso * 5 : paso);
  };

  return (
    <div className="fila titulos" ref={fila}>
      <span />
      <span />
      {CLAVES.map((clave, i) => (
        <span key={clave} className="columna">
          <b>{CORTOS[clave]}</b>
          {pesos[clave] ? (
            <>
              <i>hasta </i>
              {pesos[clave]}
            </>
          ) : (
            'no cuenta'
          )}
          {i < CLAVES.length - 1 && (
            <span
              className="tirador"
              role="slider"
              tabIndex={0}
              aria-label={`Peso entre ${CORTOS[clave].toLowerCase()} y ${CORTOS[CLAVES[i + 1]].toLowerCase()}`}
              aria-valuemin={0}
              aria-valuemax={pesos[clave] + pesos[CLAVES[i + 1]]}
              aria-valuenow={pesos[clave]}
              aria-valuetext={`${CORTOS[clave]} ${pesos[clave]}, ${CORTOS[CLAVES[i + 1]].toLowerCase()} ${pesos[CLAVES[i + 1]]}`}
              title="Arrastra para cambiar cuánto cuenta"
              onPointerDown={agarra}
              onPointerMove={(e) => {
                const a = agarre.current;
                if (a) mueve(i, a.pesos, (e.clientX - a.x) / a.porPunto);
              }}
              onPointerUp={() => (agarre.current = null)}
              onPointerCancel={() => (agarre.current = null)}
              onKeyDown={(e) => tecla(i, e)}
            />
          )}
        </span>
      ))}
      <span className="derecha">
        <b>Nota</b>100
      </span>
    </div>
  );
}
