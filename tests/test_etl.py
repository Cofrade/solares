"""Limpieza y cálculo, con datos pequeños hechos a mano. No descarga nada."""

import geopandas as gpd
import numpy as np
import pytest
from shapely import box

from etl.calculo import mide, percentil_por_grupo
from etl.catastro import Referencia, limpia
from etl.elevacion import Rejilla, lee_arcgrid, pendiente, suaviza
from etl.osm import nombre_limpio, sirve_para_conectar
from etl.usos import grupo, lee_unidades
from etl.zona import METROS


def test_referencia_rustica():
    r = Referencia.lee("19065E50300020")
    assert (r.municipio, r.poligono, r.parcela) == ("19065", 503, 20)
    assert not r.es_dominio_publico


@pytest.mark.parametrize("urbana", ["0014001WL0101S", "19065", ""])
def test_las_urbanas_no_son_rusticas(urbana):
    assert Referencia.lee(urbana) is None


def test_los_caminos_van_de_la_9000_en_adelante():
    assert Referencia.lee("19065A01509001").es_dominio_publico


def test_limpia_cuenta_cada_paso():
    formas = [box(0, 0, 200, 200), box(0, 0, 200, 200), box(0, 0, 500, 5), box(0, 0, 50, 50)]
    parcelas = gpd.GeoDataFrame(
        {
            "referencia": ["19065A00100001", "0014001WL0101S", "19065A00109001", "19065A00100002"],
            "municipio": "Brihuega",
        },
        geometry=formas,
        crs=METROS,
    )
    limpias, cuenta = limpia(parcelas, minimo_ha=1)
    assert list(limpias["referencia"]) == ["19065A00100001"]
    assert limpias["superficie_ha"].item() == pytest.approx(4)
    assert list(cuenta.values()) == [4, 3, 2, 1]


def test_lee_la_respuesta_multiparte_del_ign():
    respuesta = (
        b"--wcs\nContent-Type: application/asc\n\nncols 3\nnrows 2\nxllcorner 0\nyllcorner 0\n"
        b"cellsize 5\nNODATA_value -9999\n1.25 2 3\n4 5 -9999\n--wcs\nContent-Type: text/xml\n"
    )
    z = lee_arcgrid(respuesta)
    assert z.shape == (2, 3)
    assert z[0, 0] == pytest.approx(1.25)
    assert np.isnan(z[1, 2])


def rampa(cuesta: float, n: int = 60) -> np.ndarray:
    """Terreno que sube `cuesta` % hacia el este."""
    return np.tile(np.arange(n) * 5 * cuesta / 100, (n, 1)).astype(np.float32)


@pytest.mark.parametrize("cuesta", [0, 1, 10])
def test_pendiente_de_una_rampa(cuesta):
    assert np.nanmean(pendiente(rampa(cuesta))) == pytest.approx(cuesta, abs=1e-3)


def test_redondear_las_alturas_a_metros_falsea_la_pendiente():
    """Es lo que hace el servicio si se le pide TIFF, y por eso se le pide texto."""
    bien, redondeada = pendiente(rampa(1)), pendiente(np.round(rampa(1)))
    assert np.nanmax(bien) == pytest.approx(1, abs=1e-3)
    assert np.nanmax(redondeada) == pytest.approx(10)


def test_suavizar_quita_el_ruido_y_respeta_la_cuesta():
    ruido = np.random.default_rng(3).normal(0, 0.06, (60, 60)).astype(np.float32)
    llano, cuesta = ruido, rampa(8) + ruido
    assert np.nanmean(pendiente(llano)) > 0.6  # seis centímetros de ruido ya parecen cuesta
    assert np.nanmean(pendiente(suaviza(llano))) < 0.15
    assert np.nanmean(pendiente(suaviza(cuesta))) == pytest.approx(8, abs=0.1)


def test_suavizar_no_inventa_donde_faltan_alturas():
    z = rampa(0)
    z[30, 30] = np.nan
    assert np.isnan(suaviza(z)[28:33, 28:33]).all()
    assert np.isfinite(suaviza(z)[10, 10])


def test_percentil_por_grupo_coincide_con_numpy():
    azar = np.random.default_rng(1)
    grupos, valores = azar.integers(0, 5, 4000), azar.random(4000).astype(np.float32)
    esperado = [np.percentile(valores[grupos == g], 90, method="lower") for g in range(5)]
    assert percentil_por_grupo(grupos, valores, 0.9, 6)[:5] == pytest.approx(esperado)
    assert np.isnan(percentil_por_grupo(grupos, valores, 0.9, 6)[5])


RED = {"power": "substation", "voltage": "132000;20000"}


@pytest.mark.parametrize(
    ("etiquetas", "vale"),
    [
        (RED | {"operator": "Red Eléctrica de España"}, True),
        (RED | {"operator": "Unión Fenosa Distribución CO."}, True),
        (RED, False),  # sin operador: puede ser privada, como la del almacén de gas de Yela
        (RED | {"operator": "Adif"}, False),
        (RED | {"operator": "Iberdrola", "substation": "generation"}, False),
        ({"operator": "Iberdrola", "voltage": "20000"}, False),  # poca tensión
    ],
)
def test_solo_cuentan_las_subestaciones_de_la_red(etiquetas, vale):
    assert sirve_para_conectar(etiquetas) is vale


def test_nombres_de_subestacion():
    assert nombre_limpio("Subestación de Trillo") == "Trillo"
    assert nombre_limpio("SET Cabanillas") == "Cabanillas"
    assert nombre_limpio("Fuentes de la Alcarría") == "Fuentes de la Alcarria"


def test_lee_los_usos_y_se_queda_con_la_clase_principal():
    gml = b"""<lcv:LandCoverUnit xmlns:lcv="x" gml:id="u1"><gml:PolygonPatch><gml:exterior>
    <gml:LinearRing><gml:posList>40 -3 40 -2 41 -2 40 -3</gml:posList></gml:LinearRing>
    </gml:exterior></gml:PolygonPatch><lcv:class href="CODIIGEValue/313"/>
    <lcv:class href="CODIIGEValue/210"/></lcv:LandCoverUnit>"""
    ((clase, (forma,)),) = lee_unidades(gml).values()
    assert clase == 313
    assert forma.bounds == (-3, 40, -2, 41)  # llega como (lat, lon) y se guarda como (lon, lat)


def test_grupos_de_uso():
    assert [grupo(c) for c in (210, 313, 130, 511)] == ["libre", "bosque", "construido", "agua"]


def test_mide_solo_la_parte_aprovechable():
    """Dos parcelas de 4 ha: una limpia y otra con medio bosque en cuesta."""
    rejilla = Rejilla(x0=0, y1=400, filas=80, columnas=120)
    parcelas = gpd.GeoDataFrame(
        {"superficie_ha": [4.0, 4.0]},
        geometry=[box(50, 100, 250, 300), box(300, 100, 500, 300)],
        crs=METROS,
    )
    usos = gpd.GeoDataFrame(
        {"clase": [210, 313]}, geometry=[box(0, 0, 400, 400), box(400, 0, 600, 400)], crs=METROS
    )
    protegidas = gpd.GeoDataFrame(
        {"nombre": ["Ribera"]}, geometry=[box(0, 0, 100, 400)], crs=METROS
    )
    # Llano hasta x = 400 y, a partir de ahí, una cuesta del 20 %
    x = np.arange(120) * 5.0
    alturas = np.tile(np.maximum(x - 400, 0) * 0.2, (80, 1)).astype(np.float32)

    m = mide(parcelas, alturas, usos, protegidas, rejilla)
    assert m["protegido"].tolist() == pytest.approx([25, 0])
    assert m["bosque"].tolist() == pytest.approx([0, 50])
    assert m["util_ha"].tolist() == pytest.approx([3, 2])
    assert m["pendiente"].tolist() == pytest.approx([0, 0], abs=0.6)  # la cuesta era del bosque
    assert m["uso"].tolist() == ["cultivo herbáceo"] * 2
    assert m["espacio"].tolist() == ["Ribera", None]
