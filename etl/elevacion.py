"""Pendiente del terreno a partir del modelo de elevaciones de 5 m del IGN."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .red import descarga, en_paralelo
from .zona import BRUTO, MALLA

WCS = (
    "https://servicios.idee.es/wcs-inspire/mdt?service=WCS&version=2.0.1&request=GetCoverage"
    "&coverageId=Elevacion25830_5&format=ArcGrid&subset=x({x0},{x1})&subset=y({y0},{y1})"
)
LOTE = 2000  # metros de lado de cada petición


@dataclass(frozen=True)
class Rejilla:
    """Celdas de 5 m que cubren la zona. La fila 0 es la del norte."""

    x0: float
    y1: float
    filas: int
    columnas: int

    @classmethod
    def para(cls, limites: tuple[float, float, float, float], margen: int = 50) -> "Rejilla":
        x0, y0, x1, y1 = limites
        x0, y0 = (np.floor((v - margen) / LOTE) * LOTE for v in (x0, y0))
        x1, y1 = (np.ceil((v + margen) / LOTE) * LOTE for v in (x1, y1))
        return cls(float(x0), float(y1), int((y1 - y0) / MALLA), int((x1 - x0) / MALLA))

    @property
    def transformacion(self):
        from rasterio.transform import from_origin

        return from_origin(self.x0, self.y1, MALLA, MALLA)

    def lotes(self) -> list[tuple[int, int]]:
        n = LOTE // MALLA
        return [(f, c) for f in range(0, self.filas, n) for c in range(0, self.columnas, n)]


def lee_arcgrid(contenido: bytes) -> np.ndarray:
    """La respuesta es multiparte: cabeceras, la rejilla en texto y, a veces, otra parte detrás.

    Se pide en texto a propósito. En TIFF el servicio redondea las alturas a metros enteros y, con
    celdas de 5 m, un metro de error ya parece una cuesta del 10 %.
    """
    texto = contenido[contenido.index(b"ncols") :].decode("latin1")
    lineas, cabecera, i = texto.split("\n"), {}, 0
    while lineas[i][:1].isalpha():
        clave, valor = lineas[i].split()
        cabecera[clave.lower()] = float(valor)
        i += 1
    filas, columnas = int(cabecera["nrows"]), int(cabecera["ncols"])
    alturas = np.array(" ".join(lineas[i : i + filas]).split(), dtype=np.float32)
    alturas = alturas.reshape(filas, columnas)
    return np.where(alturas == cabecera.get("nodata_value", -9999), np.nan, alturas)


def _pide(caja: tuple[float, float, float, float]) -> Path:
    x0, y0, x1, y1 = caja
    return descarga(
        WCS.format(x0=x0, y0=y0, x1=x1, y1=y1),
        BRUTO / "mdt" / f"{x0:.0f}_{y0:.0f}.asc",
        valida=lambda b: b"ncols" in b,
    )


def cajas(rejilla: Rejilla, toca) -> list[tuple[int, int, tuple]]:
    """Lotes que tocan la zona, con sus coordenadas."""
    salida = []
    for f, c in rejilla.lotes():
        x0, y1 = rejilla.x0 + c * MALLA, rejilla.y1 - f * MALLA
        caja = (x0, y1 - LOTE, x0 + LOTE, y1)
        if toca(caja):
            salida.append((f, c, caja))
    return salida


def alturas(rejilla: Rejilla, toca) -> np.ndarray:
    z = np.full((rejilla.filas, rejilla.columnas), np.nan, dtype=np.float32)
    lotes = cajas(rejilla, toca)
    ficheros = en_paralelo(_pide, [caja for *_, caja in lotes])
    n = LOTE // MALLA
    for (f, c, _), fichero in zip(lotes, ficheros, strict=True):
        trozo = lee_arcgrid(fichero.read_bytes())[:n, :n]
        z[f : f + trozo.shape[0], c : c + trozo.shape[1]] = trozo
    return z


def suaviza(z: np.ndarray, celdas: int = 5) -> np.ndarray:
    """Media de cada celda con las de alrededor (25 m, lo que ocupa una mesa de paneles).

    El láser tiene unos centímetros de ruido y, entre celdas de 5 m, eso añade cerca de medio punto
    de pendiente a los campos llanos: justo los que más interesan.
    """
    k = celdas // 2
    huecos = np.isnan(z)
    # Sumas acumuladas: el mismo resultado que recorrer cada ventana, en una fracción del tiempo
    s = np.pad(np.where(huecos, 0, z).astype(np.float64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    n = celdas
    media = np.full_like(z, np.nan)
    media[k:-k, k:-k] = (s[n:, n:] - s[:-n, n:] - s[n:, :-n] + s[:-n, :-n]) / n**2
    if huecos.any():  # una ventana con algún hueco no vale
        h = np.pad(huecos.astype(np.int64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        roto = (h[n:, n:] - h[:-n, n:] - h[n:, :-n] + h[:-n, :-n]) > 0
        media[k:-k, k:-k][roto] = np.nan
    return media


def pendiente(z: np.ndarray, lado: float = MALLA) -> np.ndarray:
    """Pendiente en %, con el método de Horn: compara cada celda con sus ocho vecinas."""
    p = np.full_like(z, np.nan)
    no, n, ne = z[:-2, :-2], z[:-2, 1:-1], z[:-2, 2:]
    o, e = z[1:-1, :-2], z[1:-1, 2:]
    so, s, se = z[2:, :-2], z[2:, 1:-1], z[2:, 2:]
    dx = ((ne + 2 * e + se) - (no + 2 * o + so)) / (8 * lado)
    dy = ((so + 2 * s + se) - (no + 2 * n + ne)) / (8 * lado)
    p[1:-1, 1:-1] = 100 * np.hypot(dx, dy)
    return p
