"""Comprueba los datos ya cargados: que midan lo que dicen y que no se cuele nada raro."""


def uno(bd, consulta: str):
    return next(iter(bd.execute(consulta).fetchone().values()))


def test_hay_parcelas_de_los_dos_municipios(bd):
    filas = bd.execute("SELECT municipio, count(*) AS n FROM parcela GROUP BY 1 ORDER BY 1")
    cuenta = {f["municipio"]: f["n"] for f in filas}
    assert list(cuenta) == ["Brihuega", "Torija"]
    assert all(n > 300 for n in cuenta.values())


def test_las_geometrias_son_validas_y_estan_dentro(bd):
    assert uno(bd, "SELECT count(*) FROM parcela WHERE NOT ST_IsValid(geom)") == 0
    # Los límites de OSM y los del Catastro no casan al metro: se dejan 300 m
    assert uno(bd, """
        SELECT count(*) FROM parcela p JOIN municipio m ON m.nombre = p.municipio
        WHERE NOT ST_DWithin(ST_PointOnSurface(p.geom), m.geom, 300)
    """) == 0  # fmt: skip


def test_la_superficie_guardada_es_la_de_la_geometria(bd):
    peor = uno(bd, "SELECT max(abs(ST_Area(geom) / 1e4 / superficie_ha - 1)) FROM parcela")
    assert peor < 0.02  # simplificar los bordes cambia menos de un 2 %


def test_no_hay_caminos_ni_arroyos(bd):
    assert uno(bd, "SELECT count(*) FROM parcela WHERE parcela >= 9000") == 0


def test_la_subestacion_asignada_es_la_mas_cercana(bd):
    """Repite la búsqueda a lo bruto, sin índice, y compara."""
    distintas = uno(bd, """
        SELECT count(*) FROM terreno t
        WHERE abs(t.distancia_km * 1000 - (
            SELECT min(ST_Distance(t.geom, e.geom)) FROM electricidad e WHERE e.conecta)) > 1
    """)  # fmt: skip
    assert distintas == 0


def test_solo_se_usan_subestaciones_de_la_red(bd):
    assert uno(bd, """
        SELECT count(*) FROM terreno t JOIN electricidad e ON e.osm = t.subestacion
        WHERE e.operador IS NULL OR e.tension_kv < 45
    """) == 0  # fmt: skip


def test_lo_que_se_puntua_es_aprovechable(bd):
    malas = uno(bd, """
        SELECT count(*) FROM terreno WHERE descarte IS NULL AND (
            util_ha < superficie_ha / 2 OR util_ha < 1 OR pendiente IS NULL OR protegido > 50)
    """)  # fmt: skip
    assert malas == 0


def test_cada_descarte_tiene_su_motivo(bd):
    motivos = {f["descarte"] for f in bd.execute("SELECT DISTINCT descarte FROM terreno")}
    assert {"bosque", "espacio protegido"} < motivos
