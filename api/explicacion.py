"""Cuenta en un par de frases de dónde sale la nota de una parcela.

El modelo recibe los datos ya calculados y solo los redacta. Antes de enseñar su texto se comprueba
que cada cifra esté entre esos datos; si no, se le da otra oportunidad y, si vuelve a fallar, sale
la plantilla.
"""

import logging
import re
from collections import OrderedDict
from collections.abc import Mapping

from .ia import Modelo, SinModelo
from .reglas import CRITERIOS

log = logging.getLogger("solares.explicacion")
RECUERDA = 2000
MAXIMO = 420  # caracteres
GRANDE_KV = 220

# Cosas que los datos no dicen y un modelo se inventa con facilidad
PROHIBIDO = re.compile(
    r"rentab|benefici|garanti|asegur|inversi|invert|recomend|permis|licencia|ideal|perfect"
    r"|excelente|óptim|viab|econ[óo]mic|cost[eo]|precio|sol\b|radiaci|energ[íi]a solar",
    re.IGNORECASE,
)
CIFRA = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(km\b|ha\b|%|hect[áa]reas?|kil[óo]metros?|por ciento)?", re.IGNORECASE
)

INSTRUCCIONES = """Redactas la ficha de una parcela para quien busca dónde poner placas solares. \
Te dan sus datos y escribes dos frases cortas que cuentan de dónde sale su nota.

- Primera frase: su punto fuerte, con su cifra. Puedes añadir el otro dato bueno.
- Segunda frase: su punto flojo, con su cifra y los puntos que suma.
- Usa solo los datos que te dan y copia las cifras tal cual, con su coma y su unidad.
- No calcules, no compares con otras parcelas, no des consejos ni opiniones.
- No hables de dinero, permisos, sol ni energía: no están en los datos.
- Español de España, frases sencillas. Solo el texto, sin título ni listas.

Ejemplo de datos:
Nota: 78 de 100
Distancia: a 1,1 km de la subestación de Trillo, 40 de 45 puntos
Pendiente media: 1,2 % (casi llana), 31 de 35 puntos
Tamaño aprovechable: 7,3 ha, 7 de 20 puntos
Punto fuerte: la distancia
Punto flojo: el tamaño
Ejemplo de texto:
La parcela está a solo 1,1 km de la subestación de Trillo y es casi llana, con un 1,2 % de \
pendiente media. Su punto flojo es el tamaño: se aprovechan 7,3 ha y suma 7 de 20 puntos.

Ejemplo de datos:
Nota: 55 de 100
Distancia: a 7,4 km de la subestación de Cifuentes, 12 de 45 puntos
Pendiente media: 3,6 % (bastante llana), 23 de 35 puntos
Tamaño aprovechable: 34,0 ha, 20 de 20 puntos
Punto fuerte: el tamaño
Punto flojo: la distancia
Ejemplo de texto:
Con 34,0 ha aprovechables, se lleva todos los puntos de tamaño. Lo que más le resta es la \
distancia: la subestación de Cifuentes queda a 7,4 km y solo suma 12 de 45 puntos."""


def cifra(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",")


CUESTAS = ((1.5, "casi llana"), (4, "bastante llana"), (8, "algo inclinada"))
NOMBRES = {"distancia": "la distancia", "pendiente": "la pendiente", "tamano": "el tamaño"}


def cuesta(pendiente: float) -> str:
    return next((texto for tope, texto in CUESTAS if pendiente < tope), "muy inclinada")


def fuerte_y_flojo(ficha: dict, pesos: Mapping[str, int]) -> tuple[str, str]:
    """El criterio que más se acerca a su máximo y el que menos. A igualdad, el que más pesa."""
    cuentan = [c.clave for c in CRITERIOS if pesos[c.clave]]

    def parte(clave: str) -> float:
        return ficha["puntos"][clave] / pesos[clave]

    fuerte = max(cuentan, key=lambda k: (parte(k), pesos[k]))
    flojo = min(cuentan, key=lambda k: (parte(k), -pesos[k]))
    return fuerte, flojo


def donde(ficha: dict) -> str:
    nombre = ficha["subestacion"]["nombre"]
    cual = f"la subestación de {nombre}" if nombre else "la subestación más cercana"
    return (
        f"a {cifra(ficha['distancia'])} km de {cual}"
        if ficha["distancia"] >= 0.05
        else (f"junto a {cual}")
    )


def datos(ficha: dict, pesos: Mapping[str, int]) -> str:
    """Lo que ve el modelo. Todo viene escrito como debe salir."""
    puntos = {
        k: f"{ficha['puntos'][k]} de {pesos[k]} puntos" if pesos[k] else "ahora no cuenta"
        for k in pesos
    }
    fuerte, flojo = fuerte_y_flojo(ficha, pesos)
    llana = f"{cifra(ficha['pendiente'])} % ({cuesta(ficha['pendiente'])})"
    return "\n".join(
        [
            f"Nota: {ficha['nota']} de 100",
            f"Distancia: {donde(ficha)}, {puntos['distancia']}",
            f"Pendiente media: {llana}, {puntos['pendiente']}",
            f"Tamaño aprovechable: {cifra(ficha['tamano'])} ha, {puntos['tamano']}",
            f"Punto fuerte: {NOMBRES[fuerte]}",
            f"Punto flojo: {NOMBRES[flojo]}",
        ]
    )


def aviso(ficha: dict) -> str:
    """Esto lo añade siempre el código: es importante y no puede depender del modelo."""
    kv = ficha["subestacion"]["tension_kv"]
    if kv < GRANDE_KV:
        return ""
    return (
        f" Ten en cuenta que {kv} kV suele reservarse para proyectos grandes: habría que sumar "
        "parcelas vecinas."
    )


def cifras(texto: str) -> set[str]:
    """Cada número con su unidad: «16,6 %» no vale si lo que mide 16,6 son hectáreas."""
    corta = {"h": "ha", "k": "km", "p": "%", "%": "%"}
    return {f"{n} {corta[u[0].lower()]}" if u else n for n, u in CIFRA.findall(texto)}


def pega(texto: str, permitido: str) -> str | None:
    """Por qué no vale el texto del modelo, o None si vale."""
    if not 40 <= len(texto) <= MAXIMO:
        return "la longitud"
    sobran = cifras(texto) - cifras(permitido)
    if sobran:
        return f"estas cifras no están en los datos: {', '.join(sorted(sobran))}"
    if m := PROHIBIDO.search(texto):
        return f"habla de algo que no está en los datos: «{m[0]}»"
    if re.search(r"[*#\n]|[\u0400-\u9fff]", texto):
        return "el formato"
    return None


def plantilla(ficha: dict, pesos: Mapping[str, int]) -> str:
    _, flojo = fuerte_y_flojo(ficha, pesos)
    dato = {
        "distancia": "",
        "pendiente": f", con un {cifra(ficha['pendiente'])} % de media",
        "tamano": f", con {cifra(ficha['tamano'])} ha aprovechables",
    }[flojo]
    return (
        f"Es {cuesta(ficha['pendiente'])} y está {donde(ficha)}. Su punto flojo es "
        f"{NOMBRES[flojo]}{dato}: suma {ficha['puntos'][flojo]} de {pesos[flojo]} puntos."
    )


class Explicador:
    def __init__(self, modelo: Modelo) -> None:
        self._modelo = modelo
        self._hechas: OrderedDict[tuple, dict] = OrderedDict()

    def explica(self, ficha: dict, pesos: Mapping[str, int]) -> dict:
        clave = (ficha["referencia"], *pesos.values())
        if hecha := self._hechas.get(clave):
            return hecha
        try:
            texto, autor = self._con_modelo(ficha, pesos), "ia"
        except SinModelo as e:
            log.info("Plantilla para %s: %s", ficha["referencia"], e)
            # No se guarda: si el modelo vuelve, la próxima la escribirá él
            return {"texto": plantilla(ficha, pesos) + aviso(ficha), "autor": "plantilla"}
        self._hechas[clave] = {"texto": texto + aviso(ficha), "autor": autor}
        if len(self._hechas) > RECUERDA:
            self._hechas.popitem(last=False)
        return self._hechas[clave]

    def _con_modelo(self, ficha: dict, pesos: Mapping[str, int]) -> str:
        hechos = datos(ficha, pesos)
        texto = self._modelo.responde(INSTRUCCIONES, hechos)
        fallo = pega(texto, hechos)
        if fallo:
            correccion = f"{hechos}\n\nTu texto anterior no vale por {fallo}. Escríbelo otra vez."
            texto = self._modelo.responde(INSTRUCCIONES, correccion)
            fallo = pega(texto, hechos)
        if fallo:
            raise SinModelo(f"texto rechazado por {fallo}")
        return texto
