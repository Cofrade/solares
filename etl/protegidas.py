"""Zonas protegidas del Ministerio para la Transición Ecológica (2025)."""

import geopandas as gpd
import pandas as pd

from .red import descarga
from .zona import BRUTO, METROS

BANCO = (
    "https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/servicios/banco-datos-naturaleza"
)


def _lee(url: str, comprimido: str, interno: str, nombre: str, limites) -> gpd.GeoDataFrame:
    fichero = descarga(f"{BANCO}/{url}", BRUTO / "protegidas" / comprimido)
    capa = gpd.read_file(
        f"zip://{fichero}!{interno}", bbox=tuple(limites.total_bounds), columns=[nombre]
    )
    return capa.rename(columns={nombre: "nombre"}).to_crs(METROS)


def protegidas(limites: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Red Natura 2000 y espacios naturales, recortados a los municipios."""
    natura = _lee(
        "3-rn2000/PS.Natura2000_2025_gml.zip",
        "red_natura.zip",
        "PS.Natura2000_p_2025.gml",
        "text",
        limites,
    )
    natura["nombre"] = natura["nombre"].map(_texto) + " (Red Natura 2000)"
    espacios = _lee(
        "enp/Enp2025_geojson.zip", "espacios.zip", "Enp2025_p.json", "SITE_NAME", limites
    )
    espacios["nombre"] = "Paisaje protegido " + espacios["nombre"]
    juntas = gpd.GeoDataFrame(pd.concat([natura, espacios], ignore_index=True), crs=METROS)
    juntas["geometry"] = juntas.geometry.make_valid()
    return gpd.clip(juntas, limites).reset_index(drop=True)


def _texto(valor) -> str:
    """El GML puede traer el nombre repetido en varias lenguas, como lista."""
    return valor if isinstance(valor, str) else valor[0]
