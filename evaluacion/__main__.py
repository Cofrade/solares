"""Compara el modelo con las reglas sobre las mismas frases, y revisa las explicaciones.

python -m evaluacion              las dos cosas
python -m evaluacion --reglas     solo las reglas, sin modelo
"""

import json
import sys
import time
from datetime import date
from pathlib import Path

from api import bd
from api.busqueda import Lectura, convierte, lee_con_modelo, lee_con_reglas
from api.explicacion import INSTRUCCIONES, datos, pega
from api.ia import Modelo, SinModelo
from api.reglas import FILTROS, PESOS

from .frases import FRASES

RESULTADOS = Path(__file__).parent / "resultados.json"


def acierta(lectura: Lectura, filtros: dict | None, importa: dict) -> bool:
    if filtros is None:
        return lectura.vacia
    leidos = {k: convierte(k, *v) for k, v in lectura.cifras.items()}
    prioridades = {k: v for k, v in lectura.importa.items() if v != "normal"}
    iguales = leidos.keys() == filtros.keys() and all(
        abs(leidos[k] - v) < 0.06 for k, v in filtros.items()
    )
    return iguales and prioridades == importa


def evalua_busqueda(nombre: str, lee) -> dict:
    print(f"\n{nombre}")
    bien, inicio = 0, time.monotonic()
    for frase, filtros, importa in FRASES:
        try:
            lectura = lee(frase)
        except SinModelo as e:
            print(f"   falla: {frase} -> {e}", flush=True)
            continue
        if acierta(lectura, filtros, importa):
            bien += 1
        else:
            importancias = {k: v for k, v in lectura.importa.items() if v != "normal"}
            print(f"   falla: {frase} -> {lectura.cifras} {importancias}", flush=True)
    segundos = (time.monotonic() - inicio) / len(FRASES)
    print(f"{bien} de {len(FRASES)} ({segundos:.2f} s por frase)", flush=True)
    return {"aciertos": bien, "de": len(FRASES), "segundos": round(segundos, 2)}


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
        texto = modelo.responde(INSTRUCCIONES, hechos)
        fallo = pega(texto, hechos)
        bien += fallo is None
        print(f"   {'vale ' if fallo is None else 'fuera'} {ficha['nota']:3} {texto}", flush=True)
        if fallo:
            print(f"         {fallo}", flush=True)
    segundos = (time.monotonic() - inicio) / len(elegidas)
    print(f"{bien} de {len(elegidas)} pasan a la primera ({segundos:.2f} s cada una)")
    return {"aciertos": bien, "de": len(elegidas), "segundos": round(segundos, 2)}


def main() -> None:
    reglas = evalua_busqueda("Reglas", lee_con_reglas)
    if "--reglas" in sys.argv:
        return
    modelo = Modelo.del_entorno(espera=180)  # aquí se mide si acierta, no si es rápido
    if not modelo.disponible():
        sys.exit("No hay modelo: revisa IA_URL e IA_MODELO")
    resultados = {
        "fecha": date.today().isoformat(),
        "modelo": modelo.nombre,
        "busqueda": {
            "reglas": reglas,
            "modelo": evalua_busqueda(modelo.nombre, lambda f: lee_con_modelo(f, modelo)),
        },
        "explicaciones": evalua_explicaciones(modelo),
    }
    RESULTADOS.write_text(
        json.dumps(resultados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
