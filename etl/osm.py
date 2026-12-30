"""Red eléctrica, plantas solares y límites municipales, de OpenStreetMap."""

import json
import re

import geopandas as gpd
from shapely import LineString, Point, Polygon, make_valid, polygonize, unary_union

from .red import descarga
from .zona import BRUTO, GRADOS, METROS, MUNICIPIOS

OVERPASS = "https://overpass-api.de/api/interpreter"
ALREDEDOR = 25_000  # metros: la subestación más cercana puede estar en otro municipio
TENSION_MINIMA = 45_000

# Solo cuentan las de un operador de red. OSM también trae subestaciones privadas, como la del
# almacén de gas de Yela, donde una planta solar no podría conectarse.
OPERADORES = {
    "Red Eléctrica": "Red Eléctrica",
    "Unión Fenosa": "UFD",
    "UFD": "UFD",
    "Iberdrola": "i-DE",
    "i-DE": "i-DE",
}
TIPOS_AJENOS = {"traction", "generation", "minor_distribution", "industrial", "transition"}


def operador_de_red(etiquetas: dict) -> str | None:
    texto = etiquetas.get("operator", "").lower()
    return next((corto for largo, corto in OPERADORES.items() if largo.lower() in texto), None)


def tension_maxima(etiquetas: dict) -> int:
    """`voltage` puede traer varias: "132000;20000"."""
    valores = (v.strip() for v in etiquetas.get("voltage", "").split(";"))
    return max((int(v) for v in valores if v.isdigit()), default=0)


def sirve_para_conectar(etiquetas: dict) -> bool:
    return (
        etiquetas.get("substation") not in TIPOS_AJENOS
        and tension_maxima(etiquetas) >= TENSION_MINIMA
        and operador_de_red(etiquetas) is not None
    )


def nombre_limpio(nombre: str) -> str:
    """OSM mezcla "Subestación de Trillo", "SET Cabanillas" y "Alcarría" con tilde."""
    nombre = re.sub(r"^(Subestación( Eléctrica)?( de)?|SET|STR|SE|ST) ", "", nombre)
    return nombre.replace("Alcarría", "Alcarria").strip()


def geometria(elemento: dict):
    if elemento["type"] == "node":
        return Point(elemento["lon"], elemento["lat"])
    if elemento["type"] == "way":
        puntos = [(p["lon"], p["lat"]) for p in elemento["geometry"]]
        return make_valid(Polygon(puntos)) if len(puntos) > 3 else Point(puntos[0])
    lineas = [
        LineString([(p["lon"], p["lat"]) for p in m["geometry"]])
        for m in elemento["members"]
        if m["type"] == "way" and m["role"] in ("outer", "inner", "") and len(m["geometry"]) > 1
    ]
    return unary_union(polygonize(lineas))


def _consulta(nombre: str, cuerpo: str) -> list[dict]:
    fichero = descarga(
        OVERPASS,
        BRUTO / "osm" / f"{nombre}.json",
        datos={"data": f"[out:json][timeout:90];{cuerpo}out geom;"},
        valida=lambda b: b.lstrip().startswith(b"{") and b'"elements"' in b,
    )
    return json.loads(fichero.read_text(encoding="utf-8"))["elements"]


def municipios() -> gpd.GeoDataFrame:
    codigos = "|".join(m.ine for m in MUNICIPIOS)
    elementos = _consulta(
        "municipios", f'rel["boundary"="administrative"]["ine:municipio"~"^({codigos})$"];'
    )
    filas = [{"nombre": e["tags"]["name"], "geometry": geometria(e)} for e in elementos]
    return gpd.GeoDataFrame(filas, crs=GRADOS).sort_values("nombre", ignore_index=True)


def electricidad(limites: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Subestaciones y plantas solares alrededor de los municipios, con su tipo y si valen."""
    zona = limites.to_crs(METROS).buffer(ALREDEDOR).to_crs(GRADOS).total_bounds
    caja = ",".join(f"{v:.4f}" for v in (zona[1], zona[0], zona[3], zona[2]))
    elementos = _consulta(
        "electricidad",
        f'(nwr["power"="substation"]({caja});nwr["power"="plant"]["plant:source"="solar"]({caja}););',
    )
    filas = []
    for e in elementos:
        etiquetas, solar = e["tags"], e["tags"]["power"] == "plant"
        filas.append(
            {
                "osm": f"{e['type']}/{e['id']}",
                "tipo": "planta solar" if solar else "subestación",
                "nombre": nombre_limpio(etiquetas.get("name", "")) or None,
                "operador": operador_de_red(etiquetas) if not solar else None,
                "tension_kv": tension_maxima(etiquetas) // 1000 or None,
                "conecta": not solar and sirve_para_conectar(etiquetas),
                "geometry": geometria(e),
            }
        )
    capa = gpd.GeoDataFrame(filas, crs=GRADOS).sort_values("osm", ignore_index=True)
    capa["tension_kv"] = capa["tension_kv"].astype("Int64")  # si no, los huecos la hacen decimal
    return capa
