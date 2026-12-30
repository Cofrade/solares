"""De «algo llano, de más de 10 ha y cerca de la red» a filtros y pesos.

El modelo solo lee: dice qué cifras y qué prioridades aparecen en la frase. Convertir unidades,
poner límites y repartir los pesos lo hace el código. Si no hay modelo, lee un juego de reglas.
"""

import math
import re
import unicodedata
from dataclasses import dataclass, field

from .ia import Modelo, SinModelo
from .reglas import CRITERIOS, FILTROS, PESOS, ajusta

IMPORTA = {"nada": 0.0, "poco": 0.5, "normal": 1.0, "mucho": 2.0}
HA_POR_MW = 2  # Ministerio de Agricultura, AgrInfo 37
UNIDADES = {
    "distancia": {"km": 1.0, "m": 0.001},
    "pendiente": {"%": 1.0, "grados": None},  # los grados no van en proporción
    "tamano": {"ha": 1.0, "MW": HA_POR_MW, "m2": 0.0001},
}
LIMITES = {"distancia": (0.1, 50.0), "pendiente": (0.5, 100.0), "tamano": (0.0, 1000.0)}

# Lo que se entiende por estas palabras cuando no se da una cifra
LLANO, CASI_LLANO, CERCA, AL_LADO, GRANDE = 3, 5, 3, 1, 20


@dataclass
class Lectura:
    """Lo que dice la frase, sin interpretar: cifra y unidad de cada criterio, y qué importa."""

    cifras: dict[str, tuple[float, str]] = field(default_factory=dict)
    importa: dict[str, str] = field(default_factory=dict)

    @property
    def vacia(self) -> bool:
        return not self.cifras and all(v == "normal" for v in self.importa.values())


ESQUEMA = {
    "type": "object",
    "properties": {
        "habla_de_terrenos": {"type": "boolean"},
        **{
            clave: propiedad
            for criterio, unidades in UNIDADES.items()
            for clave, propiedad in (
                (f"{criterio}_cifra", {"type": ["number", "null"]}),
                (f"{criterio}_unidad", {"type": "string", "enum": list(unidades)}),
                (f"{criterio}_importa", {"type": "string", "enum": list(IMPORTA)}),
            )
        },
    },
    "additionalProperties": False,
}
ESQUEMA["required"] = list(ESQUEMA["properties"])

INSTRUCCIONES = f"""Lees lo que alguien pide al buscar un terreno para una planta solar y rellenas \
un formulario. No calculas ni conviertes nada: copias la cifra y su unidad tal como aparecen.

Hay tres criterios:
- distancia: lo lejos que puede estar, como mucho, de una subestación o de la red eléctrica.
- pendiente: la cuesta máxima que se acepta.
- tamano: la superficie mínima. Si dan la potencia de la planta, pon la cifra y la unidad MW.

Cifra de cada criterio: null si la frase no dice nada de él. Sin número, usa estos valores:
- llano o plano: {LLANO} %. Bastante llano o poca pendiente: {CASI_LLANO} %.
- cerca de la red: {CERCA} km. Al lado, pegado o junto a: {AL_LADO} km.
- grande: {GRANDE} ha.

Importancia de cada criterio:
- mucho: solo si dice que es lo más importante, lo principal, la prioridad o "sobre todo".
- poco: si dice que importa menos.
- nada: si dice que le da igual o que no importa. Entonces su cifra es null.
- normal: en cualquier otro caso, aunque dé una cifra.

habla_de_terrenos es false si la frase no describe un terreno.

Ejemplos:
"Quiero 15 hectáreas a menos de 2 km de la red" -> tamano 15 ha, distancia 2 km, pendiente null, \
todo normal.
"Para una planta de 5 megas, sobre todo que sea llano" -> tamano 5 MW, pendiente {LLANO} % y \
mucho, distancia null.
"Me da igual la cuesta, pero a 800 metros como mucho" -> pendiente null y nada, distancia 800 m.
"Una receta de lentejas" -> habla_de_terrenos false, todo null y normal."""


def lee_con_modelo(texto: str, modelo: Modelo) -> Lectura:
    r = modelo.responde_json(INSTRUCCIONES, texto, ESQUEMA)
    lectura = Lectura()
    if not r["habla_de_terrenos"]:
        return lectura
    for criterio, unidades in UNIDADES.items():
        importa, cifra = r[f"{criterio}_importa"], r[f"{criterio}_cifra"]
        unidad = r[f"{criterio}_unidad"]
        if importa not in IMPORTA or unidad not in unidades:
            raise SinModelo("El modelo se ha salido del formulario")
        lectura.importa[criterio] = importa
        # Una cifra negativa, cero o de algo que da igual no dice nada
        if isinstance(cifra, int | float) and cifra > 0 and importa != "nada":
            lectura.cifras[criterio] = (float(cifra), unidad)
    return lectura


NUMERO = r"(\d+(?:\.\d{3})+|\d+(?:[.,]\d+)?)"
CIFRAS = {
    "tamano": [
        (rf"{NUMERO}\s*(?:ha\b|hectareas?)", "ha"),
        (rf"{NUMERO}\s*(?:mw\b|megas?\b|megavatios?)", "MW"),
        (rf"{NUMERO}\s*(?:m2\b|metros cuadrados)", "m2"),
    ],
    "pendiente": [
        (rf"{NUMERO}\s*(?:%|por ciento)", "%"),
        (rf"{NUMERO}\s*grados?", "grados"),
    ],
    "distancia": [
        (rf"{NUMERO}\s*(?:km\b|kilometros?)", "km"),
        (rf"{NUMERO}\s*(?:m\b|metros?\b(?! cuadrados))", "m"),
    ],
}
PALABRAS = {
    "pendiente": [
        (r"\b(?:bastante|casi) (?:llan|plan)[oa]s?\b|\bpoca (?:pendiente|cuesta)\b", CASI_LLANO),
        (r"\b(?:llan|plan)[oa]s?\b", LLANO),
    ],
    "distancia": [
        (r"\b(?:al lado|pegad[oa]|junto|jun?tit[oa])\b", AL_LADO),
        (r"\bcerca(?:n[oa])?\b", CERCA),
    ],
    "tamano": [(r"\bgrandes?\b", GRANDE)],
}
TEMAS = {
    "distancia": r"(?:la )?(?:distancia|cercania|red|conexion|subestacion|que este cerca|cerca)",
    "pendiente": r"(?:la )?(?:pendiente|cuesta|inclinacion|que sea llan[oa]|llan[oa]|plan[oa])",
    "tamano": r"(?:el |la )?(?:tamano|superficie|extension|que sea grande|grande)",
}
DA_IGUAL = r"(?:me )?(?:dan?|es) igual|no (?:me )?importan?|sin importar"
PRIMERO = r"sobre todo|lo (?:mas importante|principal|primero|que mas (?:me )?importa)(?: es)?"
MENOS = r"(?:me )?importa(?:n)? menos|no es (?:tan )?importante"


def sin_tildes(texto: str) -> str:
    plano = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in plano if not unicodedata.combining(c))


def lee_con_reglas(texto: str) -> Lectura:
    t, lectura = sin_tildes(texto), Lectura()
    for criterio, tema in TEMAS.items():
        if re.search(rf"(?:{DA_IGUAL}) {tema}|{tema} (?:{DA_IGUAL})", t):
            lectura.importa[criterio] = "nada"
            continue
        if re.search(rf"(?:{PRIMERO}),? {tema}", t):
            lectura.importa[criterio] = "mucho"
        elif re.search(rf"{tema} (?:{MENOS})", t):
            lectura.importa[criterio] = "poco"
        for patron, unidad in CIFRAS[criterio]:
            if m := re.search(patron, t):
                miles = re.fullmatch(r"\d+(?:\.\d{3})+", m[1])
                cifra = m[1].replace(".", "") if miles else m[1].replace(",", ".")
                lectura.cifras[criterio] = (float(cifra), unidad)
                break
        else:
            for patron, valor in PALABRAS[criterio]:
                if re.search(patron, t):
                    lectura.cifras[criterio] = (valor, next(iter(UNIDADES[criterio])))
                    break
    return lectura


def convierte(criterio: str, cifra: float, unidad: str) -> float:
    factor = UNIDADES[criterio][unidad]
    valor = 100 * math.tan(math.radians(min(cifra, 45))) if factor is None else cifra * factor
    minimo, maximo = LIMITES[criterio]
    return round(min(max(valor, minimo), maximo), 1)


def numero(valor: float) -> str:
    return f"{valor:g}".replace(".", ",")


def resume(lectura: Lectura, filtros: dict[str, float]) -> str:
    """Cuenta lo que se ha aplicado de verdad. No lo escribe el modelo."""
    partes = []
    for c in CRITERIOS:
        if c.clave in lectura.cifras:
            v = numero(filtros[c.clave])
            partes.append(
                {
                    "distancia": f"a {v} km o menos",
                    "pendiente": f"hasta un {v} % de pendiente",
                    "tamano": f"desde {v} ha",
                }[c.clave]
            )
    texto = ", ".join(partes)
    nombres = {"distancia": "la distancia", "pendiente": "la pendiente", "tamano": "el tamaño"}
    for nivel, frase in (("mucho", "cuenta más"), ("poco", "cuenta menos"), ("nada", "no cuenta")):
        quienes = [nombres[k] for k, v in lectura.importa.items() if v == nivel]
        if quienes:
            texto += (". " if texto else "") + f"{' y '.join(quienes)} {frase}"
    return ". ".join(t[0].upper() + t[1:] for t in texto.split(". ")) + "."


def busca(texto: str, modelo: Modelo) -> dict:
    try:
        lectura, autor = lee_con_modelo(texto, modelo), "ia"
    except SinModelo:
        lectura, autor = lee_con_reglas(texto), "reglas"
    if lectura.vacia:
        return {
            "entendido": False,
            "filtros": FILTROS,
            "pesos": PESOS,
            "resumen": "",
            "autor": autor,
        }
    filtros = dict(FILTROS)
    for criterio, (cifra, unidad) in lectura.cifras.items():
        filtros[criterio] = convierte(criterio, cifra, unidad)
    # Lo que da igual tampoco debe filtrar
    abiertos = {c.clave: max(c.pasos) if c.cuanto_menos_mejor else min(c.pasos) for c in CRITERIOS}
    for criterio, importa in lectura.importa.items():
        if importa == "nada":
            filtros[criterio] = abiertos[criterio]
    factores = {k: IMPORTA[lectura.importa.get(k, "normal")] for k in PESOS}
    if not any(factores.values()):
        factores = dict.fromkeys(PESOS, 1.0)
    pesos = ajusta({k: PESOS[k] * factores[k] for k in PESOS})
    return {
        "entendido": True,
        "filtros": filtros,
        "pesos": pesos,
        "resumen": resume(lectura, filtros),
        "autor": autor,
    }
