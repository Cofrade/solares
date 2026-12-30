"""Uso del suelo del SIOSE de alta resolución (2017), que el IGN sirve por WFS."""

import re
from functools import partial
from pathlib import Path

import geopandas as gpd
import numpy as np
from pyproj import Transformer
from shapely import Polygon, make_valid

from .elevacion import LOTE, Rejilla, cajas
from .red import descarga, en_paralelo
from .zona import BRUTO, GRADOS, METROS

WFS = (
    "https://servicios.idee.es/wfs-inspire/ocupacion-suelo?service=WFS&version=2.0.0"
    "&request=GetFeature&typenames=lcv:LandCoverUnit&count={tope}"
    "&bbox={s:.6f},{o:.6f},{n:.6f},{e:.6f},urn:ogc:def:crs:EPSG::4258"
)
TOPE = 6000

# Nomenclatura CODIIGE, agrupada en lo que importa aquí
BOSQUE = {311, 312, 313}
AGUA = set(range(411, 420)) | set(range(511, 530))
NOMBRES = {
    210: "cultivo herbáceo",
    220: "invernadero",
    231: "frutales",
    232: "frutales",
    233: "viñedo",
    234: "olivar",
    235: "cultivo leñoso",
    236: "cultivo leñoso",
    240: "prado",
    250: "mezcla de cultivos",
    260: "cultivo con vegetación",
    311: "bosque",
    312: "bosque",
    313: "bosque",
    320: "pastizal",
    330: "matorral",
    340: "matorral y pasto",
    354: "suelo desnudo",
}


def grupo(clase: int) -> str:
    if clase in BOSQUE:
        return "bosque"
    if 100 <= clase < 200:
        return "construido"
    return "agua" if clase in AGUA else "libre"


UNIDAD = re.compile(rb"<lcv:LandCoverUnit .*?</lcv:LandCoverUnit>", re.S)
IDENTIDAD = re.compile(rb'gml:id="([^"]+)"')
CLASE = re.compile(rb"CODIIGEValue/(\d+)")
PARCHE = re.compile(rb"<gml:PolygonPatch.*?</gml:PolygonPatch>", re.S)
ANILLO = re.compile(rb"<gml:(exterior|interior)>.*?<gml:posList[^>]*>([^<]+)<", re.S)


def lee_unidades(gml: bytes) -> dict[str, tuple[int, list[Polygon]]]:
    """Lo mínimo de cada unidad: identificador, clase principal y polígonos (en lat, lon)."""
    unidades = {}
    for trozo in UNIDAD.findall(gml):
        clase = CLASE.search(trozo)  # la primera es la principal; después viene el desglose
        if not clase:
            continue
        poligonos = []
        for parche in PARCHE.findall(trozo):
            fuera, dentro = None, []
            for tipo, puntos in ANILLO.findall(parche):
                xy = np.array(puntos.split(), dtype=float).reshape(-1, 2)[:, ::-1]
                if tipo == b"exterior":
                    fuera = xy
                else:
                    dentro.append(xy)
            if fuera is not None and len(fuera) > 3:
                poligonos.append(Polygon(fuera, dentro))
        unidades[IDENTIDAD.search(trozo)[1].decode()] = (int(clase[1]), poligonos)
    return unidades


def _pide(a_grados: Transformer, caja: tuple[float, float, float, float]) -> list[Path]:
    x0, y0, x1, y1 = caja
    lon, lat = a_grados.transform([x0, x0, x1, x1], [y0, y1, y0, y1])
    fichero = descarga(
        WFS.format(tope=TOPE, s=min(lat), o=min(lon), n=max(lat), e=max(lon)),
        BRUTO / "siose" / f"{x0:.0f}_{y0:.0f}_{x1 - x0:.0f}.gml",
        valida=lambda b: b.rstrip().endswith(b"</wfs:FeatureCollection>"),
    )
    if fichero.read_bytes().count(b"<lcv:LandCoverUnit ") < TOPE:
        return [fichero]
    # Llega recortado: se parte la caja en cuatro
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    cuartos = [(x0, y0, xm, ym), (xm, y0, x1, ym), (x0, ym, xm, y1), (xm, ym, x1, y1)]
    return [f for c in cuartos for f in _pide(a_grados, c)]


def usos(rejilla: Rejilla, toca) -> gpd.GeoDataFrame:
    a_grados = Transformer.from_crs(METROS, GRADOS, always_xy=True)
    lotes = [caja for *_, caja in cajas(rejilla, toca)]
    unidades: dict[str, tuple[int, list[Polygon]]] = {}
    for ficheros in en_paralelo(partial(_pide, a_grados), lotes, a_la_vez=4):
        for fichero in ficheros:
            unidades |= lee_unidades(fichero.read_bytes())
    filas = [(clase, make_valid(p)) for clase, ps in unidades.values() for p in ps]
    clases, formas = zip(*filas, strict=True)
    return gpd.GeoDataFrame({"clase": clases}, geometry=list(formas), crs=GRADOS).to_crs(METROS)


__all__ = ["BOSQUE", "LOTE", "NOMBRES", "grupo", "lee_unidades", "usos"]
