"""Consultas a PostGIS."""

import os
from collections.abc import Mapping

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .reglas import CRITERIOS, reparte, sql_filtro, sql_puntos

URL = os.environ.get("DATABASE_URL", "postgresql://solares:solares@127.0.0.1:5436/solares")
piscina = ConnectionPool(URL, min_size=1, max_size=8, open=False, kwargs={"row_factory": dict_row})

# Los puntos se calculan solo aquí, y de aquí salen el ranking y la ficha: así siempre coinciden
PUNTOS = ", ".join(f"{sql_puntos(c)} AS p_{c.clave}" for c in CRITERIOS)
SUMA = " + ".join(f"p_{c.clave}" for c in CRITERIOS)
PUNTUADOS = f"""
    SELECT *, {SUMA} AS exacta
    FROM (
        SELECT *, {PUNTOS}
        FROM terreno
        WHERE descarte IS NULL
    ) t
"""
RANKING = f"""
    SELECT referencia, municipio, poligono, parcela,
           {", ".join(f"{c.columna} AS {c.clave}, p_{c.clave}" for c in CRITERIOS)}
    FROM ({PUNTUADOS}) t
    WHERE {" AND ".join(sql_filtro(c) for c in CRITERIOS)}
    ORDER BY exacta DESC, referencia
"""
FICHA = f"""
    SELECT t.referencia, t.municipio, t.poligono, t.parcela, t.superficie_ha, t.pendiente_p90,
           {", ".join(f"t.{c.columna} AS {c.clave}" for c in CRITERIOS)}, {PUNTOS},
           t.uso, t.espacio, t.descarte,
           t.bosque, t.construido, t.agua, t.protegido, t.ocupado,
           json_build_object('nombre', e.nombre, 'operador', e.operador,
                             'tension_kv', e.tension_kv) AS subestacion,
           ST_AsGeoJSON(ST_Transform(t.enlace, 4326), 6)::json AS enlace
    FROM terreno t JOIN electricidad e ON e.osm = t.subestacion
    WHERE t.referencia = %(referencia)s
"""
# Para pintar: todas las parcelas, también las descartadas, con lo justo
MAPA = """
    SELECT json_build_object('type', 'FeatureCollection', 'features', json_agg(json_build_object(
        'type', 'Feature', 'id', n,
        'geometry', ST_AsGeoJSON(ST_Transform(geom, 4326), 5)::json,
        'properties', json_strip_nulls(json_build_object(
            'referencia', referencia, 'descarte', descarte,
            'distancia', round(distancia_km::numeric, 2), 'pendiente', round(pendiente::numeric, 2),
            'tamano', round(util_ha::numeric, 2),
            'x', round(ST_X(centro)::numeric, 5), 'y', round(ST_Y(centro)::numeric, 5)))
    ) ORDER BY n))::text AS capa
    FROM (
        SELECT *, row_number() OVER (ORDER BY referencia) AS n,
               ST_Transform(ST_PointOnSurface(geom), 4326) AS centro
        FROM terreno
    ) t
"""
CONTEXTO = """
    SELECT json_build_object(
        'municipios', (
            SELECT json_agg(json_build_object('nombre', nombre,
                'contorno', ST_AsGeoJSON(ST_Transform(ST_Simplify(geom, 8), 4326), 5)::json)
                ORDER BY nombre)
            FROM municipio),
        'subestaciones', (
            SELECT json_agg(json_build_object('id', osm, 'nombre', nombre, 'operador', operador,
                'tension_kv', tension_kv,
                'centro', ST_AsGeoJSON(ST_Transform(ST_Centroid(geom), 4326), 5)::json,
                'recinto', ST_AsGeoJSON(ST_Transform(geom, 4326), 6)::json) ORDER BY osm)
            FROM electricidad
            WHERE osm IN (SELECT subestacion FROM terreno)),
        'cuentas', (
            SELECT json_build_object('estudiadas', count(*),
                'validas', count(*) FILTER (WHERE descarte IS NULL),
                'descartes', (SELECT json_object_agg(descarte, n) FROM (
                    SELECT descarte, count(*) AS n FROM terreno
                    WHERE descarte IS NOT NULL GROUP BY descarte ORDER BY n DESC) d))
            FROM terreno))::text AS contexto
"""


def _parametros(otros: Mapping, pesos: Mapping[str, float]) -> dict:
    return {**otros, **{f"{clave}_peso": peso for clave, peso in pesos.items()}}


def _con_nota(fila: dict) -> dict:
    """Cambia los puntos exactos por enteros que suman justo la nota."""
    puntos = reparte([fila.pop(f"p_{c.clave}") for c in CRITERIOS])
    claves = (c.clave for c in CRITERIOS)
    return {**fila, "puntos": dict(zip(claves, puntos, strict=True)), "nota": sum(puntos)}


def ranking(filtros: Mapping[str, float], pesos: Mapping[str, float]) -> list[dict]:
    with piscina.connection() as con:
        filas = con.execute(RANKING, _parametros(filtros, pesos)).fetchall()
    return [_con_nota(f) for f in filas]


def ficha(referencia: str, pesos: Mapping[str, float]) -> dict | None:
    with piscina.connection() as con:
        fila = con.execute(FICHA, _parametros({"referencia": referencia}, pesos)).fetchone()
    if not fila:
        return None
    if fila["descarte"]:
        sin_puntos = {k: v for k, v in fila.items() if not k.startswith("p_")}
        return {**sin_puntos, "puntos": None, "nota": None}
    return _con_nota(fila)


def _texto(consulta: str) -> str:
    with piscina.connection() as con:
        return next(iter(con.execute(consulta).fetchone().values()))


def mapa() -> str:
    return _texto(MAPA)


def contexto() -> str:
    return _texto(CONTEXTO)
