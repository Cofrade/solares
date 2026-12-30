"""De «algo llano, de más de 10 ha y cerca de la red» a filtros y pesos.

Unas reglas leen lo evidente: una cifra con su unidad y las palabras de siempre. Lo que ellas no ven
lo lee el modelo, y solo se le hace caso si lo que dice está en la frase. Convertir unidades, poner
límites y repartir los pesos es cosa del código. Sin modelo, se queda en lo que lean las reglas.
"""

import logging
import math
import re
import unicodedata
from dataclasses import dataclass, field

from .ia import Modelo, SinModelo
from .reglas import CRITERIOS, FILTROS, PESOS, ajusta

log = logging.getLogger("solares.busqueda")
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


TODAS = [u for unidades in UNIDADES.values() for u in unidades]
ESQUEMA = {
    "type": "object",
    "properties": {
        "condiciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "texto": {"type": "string"},
                    "criterio": {"type": "string", "enum": list(UNIDADES)},
                    "cifra": {"type": ["number", "null"]},
                    "unidad": {"type": "string", "enum": [*TODAS, "ninguna"]},
                },
                "required": ["texto", "criterio", "cifra", "unidad"],
                "additionalProperties": False,
            },
        },
        "mas_importante": {"type": "string", "enum": [*UNIDADES, "ninguno"]},
        "da_igual": {"type": "array", "items": {"type": "string", "enum": list(UNIDADES)}},
    },
    "required": ["condiciones", "mas_importante", "da_igual"],
    "additionalProperties": False,
}

INSTRUCCIONES = """Lees lo que alguien pide al buscar un terreno para placas solares y apuntas sus \
condiciones. No calculas, no conviertes unidades y no añades nada que no diga.

condiciones: una por cada cosa que pide.
- texto: las palabras de la frase que lo dicen, copiadas.
- criterio: distancia (a la red, a la conexión o a una subestación), pendiente (cuesta, \
inclinación, llano) o tamano (superficie, o potencia de la planta).
- cifra: el número que da, o null si no da ninguno. Si es un intervalo de tamaño, el menor.
- unidad: la que usa, o "ninguna".
mas_importante: el criterio que dice que es el principal. Si no lo dice, "ninguno".
da_igual: los criterios que dice que no importan. Si no lo dice, vacío.

Si la frase no describe un terreno, condiciones va vacío."""


# El modelo tiende a rellenar de más. Quién manda o qué da igual solo cuenta si la frase lo sugiere
ENFASIS = re.compile(r"sobre todo|important|principal|priori|fundamental|clave|primero|mas me impo")
INDIFERENCIA = re.compile(r"\bigual\b|lo mismo|indiferente|no (?:me |nos )?(?:import|preocup)")


def _ejemplo(*condiciones, mas_importante="ninguno", da_igual=()) -> dict:
    claves = ("texto", "criterio", "cifra", "unidad")
    return {
        "condiciones": [dict(zip(claves, c, strict=True)) for c in condiciones],
        "mas_importante": mas_importante,
        "da_igual": list(da_igual),
    }


EJEMPLOS = [
    (
        "Quiero 14 hectáreas a menos de 7 km de la línea",
        _ejemplo(
            ("14 hectáreas", "tamano", 14, "ha"),
            ("a menos de 7 km de la línea", "distancia", 7, "km"),
        ),
    ),
    (
        "Finca llanita para 6 megavatios. Lo que manda es tener la conexión a mano",
        _ejemplo(
            ("llanita", "pendiente", None, "ninguna"),
            ("6 megavatios", "tamano", 6, "MW"),
            ("la conexión a mano", "distancia", None, "ninguna"),
            mas_importante="distancia",
        ),
    ),
    (
        "La superficie no me preocupa, pero como mucho nueve grados de cuesta",
        _ejemplo(
            ("como mucho nueve grados de cuesta", "pendiente", 9, "grados"), da_igual=["tamano"]
        ),
    ),
    ("¿Quién ganó la liga?", _ejemplo()),
]


def lee_con_modelo(texto: str, modelo: Modelo) -> Lectura:
    r = modelo.responde_json(INSTRUCCIONES, texto, ESQUEMA, EJEMPLOS)
    frase = con_cifras(texto)
    palabras, numeros = set(re.findall(r"\w+", frase)), {_valor(n) for n in NUMEROS.findall(frase)}
    lectura = Lectura()
    try:
        for c in r["condiciones"]:
            trozo, criterio, cifra = con_cifras(c["texto"]), c["criterio"], c["cifra"]
            if not trozo or not set(re.findall(r"\w+", trozo)) <= palabras:
                continue  # dice haber leído algo que no está
            if cifra is None:
                lectura.cifras.setdefault(criterio, _sin_cifra(criterio, trozo))
            elif float(cifra) in numeros:
                # La unidad manda: unos kilómetros solo pueden ser distancia
                duenos = [k for k, unidades in UNIDADES.items() if c["unidad"] in unidades]
                criterio = duenos[0] if duenos else criterio
                unidad = c["unidad"] if duenos else next(iter(UNIDADES[criterio]))
                lectura.cifras.setdefault(criterio, (float(cifra), unidad))
        if not lectura.cifras and not r["da_igual"]:
            return lectura
        if r["mas_importante"] in UNIDADES and ENFASIS.search(frase):
            lectura.importa[r["mas_importante"]] = "mucho"
        for criterio in r["da_igual"] if INDIFERENCIA.search(frase) else ():
            if criterio in UNIDADES and criterio not in lectura.cifras:
                lectura.importa[criterio] = "nada"
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise SinModelo("El modelo se ha salido del formulario") from e
    return lectura


NUMERO = r"(\d+(?:\.\d{3})+|\d+(?:[.,]\d+)?)"
NUMEROS = re.compile(NUMERO)
EN_LETRA = {
    "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
    "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "veinte": 20,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
    "noventa": 90, "cien": 100,
}  # fmt: skip
CIFRAS = {
    "tamano": [
        (rf"entre {NUMERO} y {NUMERO}\s*(?:ha\b|hectareas?)", "ha"),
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


def con_cifras(texto: str) -> str:
    """Sin tildes y con los números en cifra: «quince hectáreas» pasa a «15 hectareas»."""
    letras = rf"\b(?:{'|'.join(EN_LETRA)})\b"
    return re.sub(letras, lambda m: str(EN_LETRA[m[0]]), sin_tildes(texto))


def _valor(numero: str) -> float:
    """En español el punto separa los miles, pero mucha gente lo usa de decimal."""
    if re.fullmatch(r"\d+(?:\.\d{3})+", numero):
        return float(numero.replace(".", ""))
    return float(numero.replace(",", "."))


def _sin_cifra(criterio: str, trozo: str) -> tuple[float, str]:
    """Lo que vale «llano», «cerca» o «grande», o algo que venga a decir lo mismo."""
    valor = next((v for patron, v in PALABRAS[criterio] if re.search(patron, trozo)), None)
    normal = {"pendiente": LLANO, "distancia": CERCA, "tamano": GRANDE}
    return valor or normal[criterio], next(iter(UNIDADES[criterio]))


def lee_con_reglas(texto: str) -> Lectura:
    t, lectura = con_cifras(texto), Lectura()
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
                lectura.cifras[criterio] = (_valor(m[1]), unidad)
                break
        else:
            if any(re.search(patron, t) for patron, _ in PALABRAS[criterio]):
                lectura.cifras[criterio] = _sin_cifra(criterio, t)
    return lectura


def junta(reglas: Lectura, modelo: Lectura) -> Lectura:
    """Donde las reglas ven algo, mandan ellas. El modelo completa lo que falte."""
    cifras, importa = dict(reglas.cifras), dict(reglas.importa)
    for criterio in UNIDADES:
        if criterio in cifras or importa.get(criterio) == "nada":
            continue
        if criterio in modelo.cifras:
            cifras[criterio] = modelo.cifras[criterio]
        elif modelo.importa.get(criterio) == "nada":
            importa[criterio] = "nada"
    if "mucho" not in importa.values():
        importa |= {k: v for k, v in modelo.importa.items() if v == "mucho"}
    return Lectura(cifras, importa)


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
    lectura, autor = lee_con_reglas(texto), "reglas"
    try:
        lectura, autor = junta(lectura, lee_con_modelo(texto, modelo)), "ia"
    except SinModelo as e:
        log.info("Solo reglas: %s", e)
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
