"""Prepara `datos/` desde las fuentes oficiales: `python -m etl`."""

import json
import time
from datetime import date

import geopandas as gpd
import pandas as pd
from shapely import box, prepare

from . import calculo, catastro, elevacion, osm, protegidas, usos
from .zona import DATOS, GRADOS, METROS

MINIMO_HA = 1.0  # por debajo no se plantea una planta
HOLGURA = 1.5  # metros que se simplifican los bordes

COLUMNAS = {  # decimales con los que se guarda cada medida
    "superficie_ha": 2,
    "util_ha": 2,
    "pendiente": 2,
    "pendiente_p90": 1,
    "bosque": 1,
    "construido": 1,
    "agua": 1,
    "protegido": 1,
}


def guarda(capa: gpd.GeoDataFrame, nombre: str) -> None:
    destino = DATOS / nombre
    destino.unlink(missing_ok=True)
    capa.to_crs(GRADOS).to_file(
        destino, driver="GeoJSON", COORDINATE_PRECISION=6, RFC7946="NO", WRITE_NAME="NO"
    )
    print(f"  {nombre}: {len(capa)} filas, {destino.stat().st_size / 1e6:.1f} MB")


def main() -> None:
    inicio = time.monotonic()

    def paso(texto: str) -> None:
        print(f"[{time.monotonic() - inicio:5.1f} s] {texto}", flush=True)

    paso("Municipios y red eléctrica (OpenStreetMap)")
    limites = osm.municipios()
    red = osm.electricidad(limites)
    limites_m = limites.to_crs(METROS)

    paso("Parcelas (Catastro)")
    parcelas, cuenta, fecha = catastro.todas(MINIMO_HA)

    zona = limites_m.buffer(60).union_all()
    prepare(zona)
    rejilla = elevacion.Rejilla.para(limites_m.total_bounds)

    def toca(caja) -> bool:
        return zona.intersects(box(*caja))

    paso("Relieve (IGN)")
    alturas = elevacion.alturas(rejilla, toca)
    paso("Usos del suelo (IGN)")
    suelo = usos.usos(rejilla, toca)
    paso("Zonas protegidas (MITECO)")
    espacios = protegidas.protegidas(limites_m)

    paso("Medir cada parcela")
    medidas = calculo.mide(parcelas, alturas, suelo, espacios, rejilla)
    parcelas = pd.concat([parcelas.drop(columns="superficie_oficial"), medidas], axis=1)
    parcelas = gpd.GeoDataFrame(parcelas, crs=METROS)
    # Los bordes compartidos se simplifican a la vez: no quedan huecos entre vecinas
    parcelas["geometry"] = parcelas.geometry.simplify_coverage(HOLGURA)
    parcelas = parcelas.round(COLUMNAS)

    paso("Guardar")
    guarda(parcelas, "parcelas.geojson")
    limites = limites.assign(tipo="municipio", osm=None, conecta=False)
    guarda(gpd.GeoDataFrame(pd.concat([red, limites], ignore_index=True)), "osm.geojson")
    resumen = {
        "generado": date.today().isoformat(),
        "catastro": fecha,
        "pasos": cuenta,
        "espacios protegidos": sorted(espacios["nombre"]),
    }
    (DATOS / "resumen.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    paso("Listo")


if __name__ == "__main__":
    main()
