import type { Contexto, PorCriterio } from '../api.ts';
import { CORTOS, entero, ritmo } from '../formato.ts';
import { FUENTES } from '../fuentes.ts';

interface Props {
  contexto: Contexto;
  pesos: PorCriterio;
}

export function Calculo({ contexto, pesos }: Props) {
  const { estudiadas, validas } = contexto.cuentas;
  return (
    <div id="calculo" popover="auto">
      <h2>La nota suma tres cosas</h2>
      <dl>
        {contexto.criterios.map((c) => (
          <div key={c.clave}>
            <dt>{CORTOS[c.clave]}</dt>
            <dd>{pesos[c.clave] ? ritmo(c, pesos[c.clave]) : 'Ahora no cuenta.'}</dd>
          </div>
        ))}
      </dl>
      <p>
        Arrastra las separaciones de la cabecera para cambiar cuánto cuenta cada una. La IA no
        interviene en la nota.
      </p>
      <p>
        De {entero(estudiadas)} parcelas, {entero(estudiadas - validas)} no se puntúan: son bosque,
        zona protegida o ya tienen algo construido.
      </p>
      <p className="fuentes">
        Datos de{' '}
        {FUENTES.map(({ nombre, url }, i) => (
          <span key={url}>
            {i > 0 && ', '}
            <a href={url} target="_blank" rel="noreferrer">
              {nombre}
            </a>
          </span>
        ))}
      </p>
    </div>
  );
}
