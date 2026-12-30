import { memo } from 'react';
import { CLAVES, type Clave, type Parcela, type PorCriterio } from '../api.ts';
import { medida } from '../formato.ts';

const TOPE = 200;
const UNIDADES: Record<Clave, string> = { distancia: 'km', pendiente: '%', tamano: 'ha' };

interface Props {
  parcelas: Parcela[];
  pesos: PorCriterio;
  elegida: string | null;
  senalada: string | null;
  onElegir: (referencia: string) => void;
  onSenalar: (referencia: string | null) => void;
}

export function Ranking({ parcelas, pesos, elegida, senalada, onElegir, onSenalar }: Props) {
  if (!parcelas.length) {
    return (
      <div className="vacio">
        <p>Ninguna parcela cumple los tres filtros.</p>
        <p>Prueba a subir la distancia o la pendiente, o a bajar el tamaño.</p>
      </div>
    );
  }
  return (
    <ol className="lista" onPointerLeave={() => onSenalar(null)}>
      {parcelas.slice(0, TOPE).map((p, i) => (
        <Fila
          key={p.referencia}
          puesto={i + 1}
          parcela={p}
          pesos={pesos}
          elegida={p.referencia === elegida}
          senalada={p.referencia === senalada}
          onElegir={onElegir}
          onSenalar={onSenalar}
        />
      ))}
      {parcelas.length > TOPE && (
        <li className="resto">Aquí salen las {TOPE} mejores. En el mapa están todas.</li>
      )}
    </ol>
  );
}

interface PropsFila extends Pick<Props, 'pesos' | 'onElegir' | 'onSenalar'> {
  puesto: number;
  parcela: Parcela;
  elegida: boolean;
  senalada: boolean;
}

const Fila = memo(function Fila(p: PropsFila) {
  const { parcela: q, pesos } = p;
  return (
    <li>
      <button
        type="button"
        className={p.senalada ? 'fila parcela senalada' : 'fila parcela'}
        data-referencia={q.referencia}
        aria-pressed={p.elegida}
        onClick={() => p.onElegir(q.referencia)}
        onPointerEnter={() => p.onSenalar(q.referencia)}
      >
        <span className="puesto">{p.puesto}</span>
        <span className="nombre">
          Polígono {q.poligono}
          <small>parcela {q.parcela}</small>
        </span>
        {CLAVES.map((c) => (
          <span key={c} className="medida">
            {medida(q[c], UNIDADES[c])}
            <Barra puntos={q.puntos[c]} de={pesos[c]} />
          </span>
        ))}
        <span className="nota">{q.nota}</span>
      </button>
    </li>
  );
});

export function Barra({ puntos, de }: { puntos: number; de: number }) {
  return (
    <span className="barra">
      <i style={{ width: `${de ? (100 * puntos) / de : 0}%` }} />
    </span>
  );
}
