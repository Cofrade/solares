import type { CSSProperties } from 'react';
import type { Capa, Clave, Criterio, PorCriterio } from '../api.ts';
import { cuantas, FILTROS, tope } from '../formato.ts';

interface Props {
  criterios: Criterio[];
  capa: Capa;
  valores: PorCriterio;
  total: number;
  onCambio: (clave: Clave, valor: number) => void;
  onListo: () => void;
}

/** Cuántas parcelas válidas caen en cada posición del mando. */
export function reparto(criterio: Criterio, capa: Capa): number[] {
  const { pasos, clave, menos_es_mejor } = criterio;
  const cuenta = pasos.map(() => 0);
  for (const { properties: p } of capa.features) {
    if (p.descarte) continue;
    const i = menos_es_mejor
      ? pasos.findIndex((paso) => p[clave] <= paso)
      : pasos.findLastIndex((paso) => p[clave] >= paso);
    if (i >= 0) cuenta[i]++;
  }
  return cuenta;
}

export function Filtros({ criterios, capa, valores, total, onCambio, onListo }: Props) {
  return (
    <form className="filtros" aria-label="Filtros" onSubmit={(e) => e.preventDefault()}>
      {criterios.map((c) => (
        <Filtro key={c.clave} criterio={c} capa={capa} valor={valores[c.clave]} onCambio={onCambio} />
      ))}
      <button type="button" className="boton aplicar" onClick={onListo}>
        Ver {cuantas(total)}
      </button>
    </form>
  );
}

interface PropsFiltro {
  criterio: Criterio;
  capa: Capa;
  valor: number;
  onCambio: Props['onCambio'];
}

function Filtro({ criterio: c, capa, valor, onCambio }: PropsFiltro) {
  const cuenta = reparto(c, capa);
  const maximo = Math.sqrt(Math.max(...cuenta, 1));
  // El valor puede venir de la búsqueda escrita y no estar entre los pasos: se usa el más cercano
  const distancias = c.pasos.map((p) => Math.abs(p - valor));
  const i = distancias.indexOf(Math.min(...distancias));
  const avance = { '--v': `${(100 * i) / (c.pasos.length - 1)}%` } as CSSProperties;
  const id = `mando-${c.clave}`;
  // Con `htmlFor`: sin él, la etiqueta sería del <output>, que también admite una
  return (
    <label className={c.menos_es_mejor ? 'filtro' : 'filtro desde'} htmlFor={id}>
      <span>{FILTROS[c.clave]}</span>
      <output aria-hidden="true">{tope(valor, c.unidad)}</output>
      <span className="histograma" aria-hidden="true">
        {cuenta.map((n, j) => (
          <i
            key={c.pasos[j]}
            className={(c.menos_es_mejor ? j <= i : j >= i) ? 'dentro' : undefined}
            style={{ height: `${(100 * Math.sqrt(n)) / maximo}%` }}
          />
        ))}
      </span>
      <input
        id={id}
        type="range"
        min={0}
        max={c.pasos.length - 1}
        value={i}
        style={avance}
        aria-valuetext={tope(valor, c.unidad)}
        onChange={(e) => onCambio(c.clave, c.pasos[e.target.valueAsNumber])}
      />
    </label>
  );
}
