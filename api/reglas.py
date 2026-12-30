"""Las reglas de la nota, en un solo sitio.

Cada criterio da puntos en línea recta entre un valor malo (0 puntos) y uno bueno (todos). Para
buscar terrenos para otra cosa bastaría con cambiar esta lista: el resto del programa no sabe de
placas solares.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

TOTAL = 100


@dataclass(frozen=True)
class Criterio:
    clave: str  # como se llama en la API
    columna: str  # de la vista `terreno`
    nombre: str
    unidad: str
    peso: int  # puntos que vale si no se cambia
    malo: float
    bueno: float
    filtro: float  # valor de partida del filtro
    pasos: tuple[float, ...]  # posiciones del mando

    @property
    def cuanto_menos_mejor(self) -> bool:
        return self.bueno < self.malo

    def puntos(self, valor: float, peso: float) -> float:
        parte = (valor - self.malo) / (self.bueno - self.malo)
        return peso * min(max(parte, 0), 1)

    def cumple(self, valor: float, limite: float) -> bool:
        return valor <= limite if self.cuanto_menos_mejor else valor >= limite


CRITERIOS = (
    # 10 km de línea eléctrica ya son más de un millón de euros (BOE, Orden IET/2660/2015)
    Criterio(
        clave="distancia",
        columna="distancia_km",
        nombre="Distancia a la subestación",
        unidad="km",
        peso=45,
        malo=10,
        bueno=0,
        filtro=8,
        pasos=tuple(i / 2 for i in range(1, 25)),
    ),
    # Los seguidores solares menos flexibles admiten un 10 % de pendiente
    Criterio(
        clave="pendiente",
        columna="pendiente",
        nombre="Pendiente media",
        unidad="%",
        peso=35,
        malo=10,
        bueno=0,
        filtro=10,
        pasos=tuple(range(1, 21)),
    ),
    # 20 ha dan para unos 10 MW, a 2 ha por MW (Ministerio de Agricultura, AgrInfo 37)
    Criterio(
        clave="tamano",
        columna="util_ha",
        nombre="Tamaño aprovechable",
        unidad="ha",
        peso=20,
        malo=0,
        bueno=20,
        filtro=5,
        pasos=(1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30, 50, 100),
    ),
)
PESOS = {c.clave: c.peso for c in CRITERIOS}
FILTROS = {c.clave: c.filtro for c in CRITERIOS}


def reparte(valores: Sequence[float], total: int | None = None) -> list[int]:
    """Redondea a enteros sin que se note: la suma de las partes es siempre el total redondeado."""
    total = round(sum(valores)) if total is None else total
    enteros = [int(v) for v in valores]
    faltan = total - sum(enteros)
    por_resto = sorted(range(len(valores)), key=lambda i: enteros[i] - valores[i])
    for i in por_resto[:faltan]:
        enteros[i] += 1
    return enteros


def ajusta(pesos: Mapping[str, float]) -> dict[str, int]:
    """Lleva unos pesos cualesquiera a enteros que suman 100."""
    suma = sum(pesos[c.clave] for c in CRITERIOS)
    if suma <= 0:
        raise ValueError("Algún criterio tiene que contar")
    exactos = [pesos[c.clave] * TOTAL / suma for c in CRITERIOS]
    return dict(zip((c.clave for c in CRITERIOS), reparte(exactos, TOTAL), strict=True))


def sql_puntos(criterio: Criterio) -> str:
    """La misma cuenta que `Criterio.puntos`, para que la haga la base de datos."""
    tramo = criterio.bueno - criterio.malo
    parte = f"({criterio.columna} - {criterio.malo}) / ({tramo})"
    return f"%({criterio.clave}_peso)s * least(greatest({parte}, 0), 1)"


def sql_filtro(criterio: Criterio) -> str:
    signo = "<=" if criterio.cuanto_menos_mejor else ">="
    return f"{criterio.columna} {signo} %({criterio.clave})s"
