"""Mide cada parcela sobre una misma rejilla de 5 m: pendiente, usos y zonas protegidas."""

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio.features import rasterize

from .elevacion import Rejilla, pendiente, suaviza
from .usos import NOMBRES, grupo

ESTORBOS = ("bosque", "construido", "agua", "protegido")  # lo que no se puede aprovechar


def pinta(formas, valores, rejilla: Rejilla, tipo) -> np.ndarray:
    """Pasa polígonos a la rejilla: cada celda toma el valor del que contiene su centro."""
    return rasterize(
        zip(formas, valores, strict=True),
        out_shape=(rejilla.filas, rejilla.columnas),
        transform=rejilla.transformacion,
        fill=0,
        dtype=tipo,
    )


def percentil_por_grupo(grupos: np.ndarray, valores: np.ndarray, q: float, n: int) -> np.ndarray:
    """Percentil de los valores de cada grupo, sin recorrerlos uno a uno."""
    orden = np.lexsort((valores, grupos))
    grupos, valores = grupos[orden], valores[orden]
    inicio = np.searchsorted(grupos, np.arange(n))
    cuantos = np.bincount(grupos, minlength=n)
    sitio = inicio + np.maximum((q * (cuantos - 1)).astype(int), 0)
    return np.where(cuantos > 0, valores[np.minimum(sitio, len(valores) - 1)], np.nan)


def moda_por_grupo(grupos: np.ndarray, valores: np.ndarray, n: int) -> np.ndarray:
    """Valor más repetido en cada grupo (0 si está vacío)."""
    cuenta = pd.Series(1, index=[grupos, valores]).groupby(level=[0, 1]).size()
    mejor = cuenta.groupby(level=0).idxmax()
    salida = np.zeros(n, dtype=int)
    salida[mejor.index] = [v for _, v in mejor]
    return salida


def mide(
    parcelas: gpd.GeoDataFrame,
    alturas: np.ndarray,
    usos: gpd.GeoDataFrame,
    protegidas: gpd.GeoDataFrame,
    rejilla: Rejilla,
) -> pd.DataFrame:
    n = len(parcelas)
    de_quien = pinta(parcelas.geometry, range(1, n + 1), rejilla, np.int32)
    dentro = de_quien > 0
    grupos = de_quien[dentro] - 1

    clase = pinta(usos.geometry, usos["clase"], rejilla, np.int16)[dentro]
    espacio = pinta(protegidas.geometry, range(1, len(protegidas) + 1), rejilla, np.int16)[dentro]
    cuesta = pendiente(suaviza(alturas))[dentro]

    clases = np.unique(clase)
    capas = {
        nombre: np.isin(clase, [c for c in clases if grupo(int(c)) == nombre])
        for nombre in ("bosque", "construido", "agua")
    }
    capas["protegido"] = espacio > 0
    util = ~np.logical_or.reduce(list(capas.values())) & np.isfinite(cuesta)

    celdas = np.maximum(np.bincount(grupos, minlength=n), 1)

    def fraccion(marca: np.ndarray) -> np.ndarray:
        return np.bincount(grupos, weights=marca, minlength=n) / celdas

    medidas = pd.DataFrame({nombre: 100 * fraccion(m) for nombre, m in capas.items()})
    medidas["util_ha"] = parcelas["superficie_ha"].to_numpy() * fraccion(util)

    g, c = grupos[util], cuesta[util]
    suma = np.bincount(g, weights=c, minlength=n)
    with np.errstate(invalid="ignore", divide="ignore"):
        medidas["pendiente"] = suma / np.bincount(g, minlength=n)
    medidas["pendiente_p90"] = percentil_por_grupo(g, c, 0.9, n)

    # El uso que se enseña es el de la parte aprovechable; si no la hay, el de toda la parcela
    libre, todo = moda_por_grupo(g, clase[util], n), moda_por_grupo(grupos, clase, n)
    medidas["uso"] = [
        NOMBRES.get(int(v), "suelo construido" if 100 <= v < 200 else "otro")
        for v in np.where(libre > 0, libre, todo)
    ]
    cual = moda_por_grupo(grupos[espacio > 0], espacio[espacio > 0], n)
    nombres = [None, *protegidas["nombre"]]
    medidas["espacio"] = pd.Series([nombres[i] for i in cual], dtype=object)
    return medidas
