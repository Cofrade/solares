"""La API contra PostGIS, con los datos que van en el repositorio."""

import json

import pytest

from api.explicacion import datos, pega, plantilla
from api.reglas import CRITERIOS, PESOS

MEJOR = "19065E50300020"


def ranking(api, **parametros) -> dict:
    r = api.get("/api/ranking", params=parametros)
    assert r.status_code == 200, r.text
    return r.json()


def test_el_ranking_va_de_mayor_a_menor_y_cumple_los_filtros(api):
    r = ranking(api, distancia=6, pendiente=5, tamano=10)
    notas = [p["nota"] for p in r["parcelas"]]
    assert r["total"] == len(notas) > 10
    assert notas == sorted(notas, reverse=True)
    assert all(p["distancia"] <= 6 and p["pendiente"] <= 5 for p in r["parcelas"])
    assert all(p["tamano"] >= 10 for p in r["parcelas"])


def test_la_base_y_el_codigo_dan_la_misma_nota(api):
    """La nota la calcula SQL; aquí se repite en Python con las reglas y tienen que coincidir."""
    pesos = {"peso_distancia": 30, "peso_pendiente": 50, "peso_tamano": 20}
    for p in ranking(api, distancia=20, pendiente=100, tamano=0, **pesos)["parcelas"]:
        exacta = sum(c.puntos(p[c.clave], pesos[f"peso_{c.clave}"]) for c in CRITERIOS)
        assert p["nota"] == pytest.approx(exacta, abs=0.51)
        assert sum(p["puntos"].values()) == p["nota"]


@pytest.mark.parametrize(("filtro", "valores"), [
    ("distancia", (1, 3, 8, 20)), ("pendiente", (1, 4, 10, 60)), ("tamano", (60, 15, 5, 1)),
])  # fmt: skip
def test_aflojar_un_filtro_nunca_quita_parcelas(api, filtro, valores):
    antes = set()
    for valor in valores:
        ahora = {p["referencia"] for p in ranking(api, **{filtro: valor})["parcelas"]}
        assert antes <= ahora
        antes = ahora


def test_cambiar_los_pesos_cambia_el_orden_pero_no_quien_cumple(api):
    normal = ranking(api)["parcelas"]
    grandes = ranking(api, peso_distancia=0, peso_pendiente=0, peso_tamano=100)["parcelas"]
    assert {p["referencia"] for p in normal} == {p["referencia"] for p in grandes}
    assert grandes[0]["tamano"] >= 20 and grandes[0]["nota"] == 100
    assert [p["referencia"] for p in normal[:10]] != [p["referencia"] for p in grandes[:10]]


def test_la_ficha_cuadra_con_el_ranking(api):
    """En todas: antes se calculaban por separado y en algún «,5» redondeaban distinto."""
    pesos = {"peso_distancia": 41, "peso_pendiente": 33, "peso_tamano": 26}
    for p in ranking(api, tamano=8, **pesos)["parcelas"]:
        ficha = api.get(f"/api/parcelas/{p['referencia']}", params=pesos).json()
        assert (ficha["nota"], ficha["puntos"]) == (p["nota"], p["puntos"])
    assert ficha["subestacion"]["tension_kv"] >= 45
    assert ficha["enlace"]["type"] == "LineString"


def test_una_descartada_dice_por_que(api, bd):
    fila = bd.execute("SELECT referencia FROM terreno WHERE descarte = 'bosque' LIMIT 1").fetchone()
    ficha = api.get(f"/api/parcelas/{fila['referencia']}").json()
    assert ficha["descarte"] == "bosque"
    assert ficha["nota"] is None


@pytest.mark.parametrize("parametros", [
    {"distancia": -1}, {"pendiente": "mucha"}, {"tamano": -5}, {"peso_tamano": 101},
    dict.fromkeys((f"peso_{c}" for c in PESOS), 0),
])  # fmt: skip
def test_rechaza_lo_que_no_tiene_sentido(api, parametros):
    assert api.get("/api/ranking", params=parametros).status_code == 422


def test_parcelas_que_no_existen(api):
    assert api.get("/api/parcelas/19065A99999999").status_code == 404
    assert api.get("/api/parcelas/'; DROP TABLE parcela --").status_code == 422


def test_el_mapa_no_se_vuelve_a_enviar_si_no_ha_cambiado(api):
    r = api.get("/api/mapa")
    capa = json.loads(r.content)
    assert r.headers["content-type"] == "application/geo+json"
    assert any(f["id"] and f["properties"]["referencia"] == MEJOR for f in capa["features"])
    otra = api.get("/api/mapa", headers={"If-None-Match": r.headers["etag"]})
    assert otra.status_code == 304


def test_la_busqueda_se_puede_aplicar_tal_cual(api):
    b = api.post("/api/busqueda", json={"texto": "llano y de más de 10 ha"}).json()
    assert b["entendido"]
    pesos = {f"peso_{k}": v for k, v in b["pesos"].items()}
    parcelas = ranking(api, **b["filtros"], **pesos)["parcelas"]
    assert parcelas
    assert all(p["pendiente"] <= 3 and p["tamano"] >= 10 for p in parcelas)


@pytest.mark.parametrize("texto", ["", "a" * 201])
def test_no_admite_frases_vacias_ni_larguisimas(api, texto):
    assert api.post("/api/busqueda", json={"texto": texto}).status_code == 422


def test_cada_parcela_tiene_su_explicacion(api):
    """Sin modelo sale la plantilla, y también pasa el control de cifras."""
    for p in ranking(api, distancia=12, pendiente=30, tamano=1)["parcelas"][::40]:
        url = f"/api/parcelas/{p['referencia']}"
        assert api.get(f"{url}/explicacion").json()["autor"] == "plantilla"
        ficha = api.get(url).json()
        assert pega(plantilla(ficha, PESOS), datos(ficha, PESOS)) is None


def test_una_descartada_no_tiene_nota_que_explicar(api, bd):
    r = bd.execute("SELECT referencia FROM terreno WHERE descarte IS NOT NULL LIMIT 1").fetchone()
    assert api.get(f"/api/parcelas/{r['referencia']}/explicacion").status_code == 404
