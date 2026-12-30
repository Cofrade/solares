"""Compara el modelo con las reglas sobre las mismas frases, y revisa las explicaciones.

python -m evaluacion              las dos cosas
python -m evaluacion --reglas     solo las reglas, sin modelo
"""

import json
import os
import sys
import time
from datetime import date
from pathlib import Path

from api import bd
from api.busqueda import Lectura, convierte, junta, lee_con_modelo, lee_con_reglas
from api.explicacion import EJEMPLOS, INSTRUCCIONES, datos, pega
from api.ia import Modelo, SinModelo
from api.reglas import FILTROS, PESOS

from .frases import AJUSTE, RESERVA, Frase

RESULTADOS = Path(__file__).parent / "resultados.json"


def acierta(lectura: Lectura, filtros: dict | None, importa: dict) -> bool:
    if filtros is None:
        return lectura.vacia
    leidos = {k: convierte(k, *v) for k, v in lectura.cifras.items()}
    prioridades = {k: v for k, v in lectura.importa.items() if v != "normal"}
    iguales = leidos.keys() == filtros.keys() and all(
        any(abs(leidos[k] - x) < 0.06 for x in (v if isinstance(v, tuple) else (v,)))
        for k, v in filtros.items()
    )
    return iguales and prioridades == importa


def evalua_busqueda(nombre: str, lector, frases: list[Frase]) -> tuple[int, float]:
    print(f"\n{nombre}")
    bien, inicio = 0, time.monotonic()
    for frase, filtros, importa in frases:
        try:
            lectura = lector(frase)
        except SinModelo as e:
            print(f"   falla: {frase} -> {e}", flush=True)
            continue
        if acierta(lectura, filtros, importa):
            bien += 1
        else:
            importancias = {k: v for k, v in lectura.importa.items() if v != "normal"}
            print(f"   falla: {frase} -> {lectura.cifras} {importancias}", flush=True)
    segundos = (time.monotonic() - inicio) / len(frases)
    print(f"{bien} de {len(frases)} ({segundos:.2f} s por frase)", flush=True)
    return bien, round(segundos, 2)


def evalua_explicaciones(modelo: Modelo, cuantas: int = 20) -> dict:
    """Parcelas repartidas por todo el ranking. Vale la que pasa la revisión a la primera."""
    bd.piscina.open(wait=True, timeout=10)
    todas = bd.ranking(FILTROS | {"distancia": 12, "pendiente": 30, "tamano": 1}, PESOS)
    elegidas = todas[:: max(len(todas) // cuantas, 1)][:cuantas]
    bien, inicio = 0, time.monotonic()
    print("\nExplicaciones")
    for parcela in elegidas:
        ficha = bd.ficha(parcela["referencia"], PESOS)
        hechos = datos(ficha, PESOS)
        texto = modelo.responde(INSTRUCCIONES, hechos, ejemplos=EJEMPLOS)
        fallo = pega(texto, hechos)
        bien += fallo is None
        print(f"   {'vale ' if fallo is None else 'fuera'} {ficha['nota']:3} {texto}", flush=True)
        if fallo:
            print(f"         {fallo}", flush=True)
    segundos = (time.monotonic() - inicio) / len(elegidas)
    print(f"{bien} de {len(elegidas)} pasan a la primera ({segundos:.2f} s cada una)")
    bd.piscina.close()
    return {"parcelas": len(elegidas), "validas": bien, "segundos": round(segundos, 2)}


def main() -> None:
    afina = "ajuste" in sys.argv
    frases = AJUSTE if afina else RESERVA
    os.environ.setdefault("IA_URL", "http://localhost:11434/v1")
    os.environ.setdefault("IA_MODELO", "qwen2.5:7b")
    modelo = Modelo.del_entorno(espera=180)  # aquí se mide si acierta, no si es rápido
    if not modelo.disponible():
        sys.exit("No hay modelo: revisa IA_URL e IA_MODELO")
    leidas: dict[str, Lectura] = {}

    def con_modelo(frase: str) -> Lectura:
        leidas[frase] = lee_con_modelo(frase, modelo)
        return leidas[frase]

    def juntos(frase: str) -> Lectura:
        return junta(lee_con_reglas(frase), leidas.get(frase, Lectura()))

    reglas, _ = evalua_busqueda("Solo reglas", lee_con_reglas, frases)
    solo, segundos = evalua_busqueda("Solo modelo", con_modelo, frases)
    los_dos, _ = evalua_busqueda("Reglas y modelo", juntos, frases)
    if afina:
        return
    resultados = {
        "fecha": date.today().isoformat(),
        "modelo": modelo.nombre,
        "busqueda": {
            "frases": len(frases),
            "reglas": reglas,
            "modelo": solo,
            "juntos": los_dos,
            "segundos": segundos,
        },
        "explicaciones": evalua_explicaciones(modelo),
    }
    RESULTADOS.write_text(
        json.dumps(resultados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
