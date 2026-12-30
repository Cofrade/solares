import { useRef, useState, type FormEvent } from 'react';
import { type Busqueda, pideBusqueda } from '../api.ts';

interface Props {
  onResultado: (busqueda: Busqueda) => void;
  onDeshacer: () => void;
}

/** Se escribe lo que se busca y los mandos se colocan solos. */
export function Buscador({ onResultado, onDeshacer }: Props) {
  const [texto, ponTexto] = useState('');
  const [estado, ponEstado] = useState<'quieto' | 'pensando' | 'hecho' | 'nada' | 'falla'>('quieto');
  const [resumen, ponResumen] = useState('');
  const cortar = useRef<AbortController | null>(null);

  const busca = async (e: FormEvent) => {
    e.preventDefault();
    if (!texto.trim()) return;
    cortar.current?.abort();
    const esta = new AbortController();
    cortar.current = esta;
    ponEstado('pensando');
    try {
      const r = await pideBusqueda(texto.trim(), esta.signal);
      ponResumen(r.resumen);
      ponEstado(r.entendido ? 'hecho' : 'nada');
      if (r.entendido) onResultado(r);
    } catch (error) {
      if (esta.signal.aborted) return;
      console.error(error);
      ponEstado('falla');
    }
  };

  return (
    <form className="buscador" role="search" onSubmit={busca}>
      <div className="caja">
        <input
          type="text"
          value={texto}
          maxLength={200}
          aria-label="Describe el terreno que buscas"
          placeholder="Llano, de más de 10 ha y cerca de la red"
          onChange={(e) => ponTexto(e.target.value)}
        />
        <button type="submit" className="boton" disabled={estado === 'pensando'}>
          {estado === 'pensando' ? 'Leyendo' : 'Buscar'}
        </button>
      </div>
      <p className="respuesta" role="status">
        {estado === 'hecho' && (
          <>
            {resumen}{' '}
            <button
              type="button"
              className="enlace"
              onClick={() => {
                onDeshacer();
                ponEstado('quieto');
              }}
            >
              Deshacer
            </button>
          </>
        )}
        {estado === 'nada' && 'No he sacado ningún criterio. Prueba con tamaño, pendiente o distancia.'}
        {estado === 'falla' && 'La búsqueda no responde. Usa los mandos mientras tanto.'}
      </p>
    </form>
  );
}
