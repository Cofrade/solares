"""La IA con un modelo de mentira: qué se le pide, qué se acepta y qué pasa cuando falla."""

import json

import httpx
import pytest

from api.busqueda import busca, lee_con_modelo, lee_con_reglas
from api.explicacion import Explicador, datos, pega, plantilla
from api.ia import Modelo
from api.reglas import FILTROS, PESOS
from evaluacion.__main__ import acierta
from evaluacion.frases import AJUSTE, RESERVA


def modelo(*respuestas) -> Modelo:
    """Contesta lo que se le dice, en orden, y apunta en `preguntas` lo que le llega."""
    pendientes, preguntas = list(respuestas), []

    def contesta(peticion: httpx.Request) -> httpx.Response:
        if peticion.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "prueba"}]})
        preguntas.append([m["content"] for m in json.loads(peticion.content)["messages"]])
        r = pendientes.pop(0)
        if isinstance(r, int):
            return httpx.Response(r)
        texto = r if isinstance(r, str) else json.dumps(r)
        return httpx.Response(200, json={"choices": [{"message": {"content": texto}}]})

    m = Modelo("http://ia.test/v1", "prueba", transporte=httpx.MockTransport(contesta))
    m.preguntas = preguntas
    return m


SIN_MODELO = Modelo(None, None)


def leido(*condiciones, mas_importante="ninguno", da_igual=()) -> dict:
    """Lo que devolvería el modelo: (texto, criterio, cifra, unidad) por cada condición."""
    claves = ("texto", "criterio", "cifra", "unidad")
    return {
        "condiciones": [dict(zip(claves, c, strict=True)) for c in condiciones],
        "mas_importante": mas_importante,
        "da_igual": list(da_igual),
    }


# --- Búsqueda


def test_el_codigo_convierte_lo_que_se_lee():
    r = busca("Una planta de 5 megas en un sitio llano", SIN_MODELO)
    assert r["filtros"] == FILTROS | {"tamano": 10, "pendiente": 3}  # 2 ha por MW
    assert (r["pesos"], r["autor"]) == (PESOS, "reglas")
    assert r["resumen"] == "Hasta un 3 % de pendiente, desde 10 ha."


def test_el_modelo_completa_lo_que_las_reglas_no_ven():
    frase = "Quince hectáreas sin apenas inclinación"
    m = modelo(leido(("sin apenas inclinación", "pendiente", None, "ninguna")))
    r = busca(frase, m)
    assert m.preguntas[0][-1] == frase
    assert r["filtros"] == FILTROS | {"tamano": 15, "pendiente": 3}
    assert r["autor"] == "ia"


def test_donde_las_reglas_ven_algo_mandan_ellas():
    m = modelo(leido(("más de 10 ha", "tamano", 10, "MW")))
    assert busca("Más de 10 ha", m)["filtros"]["tamano"] == 10  # y no 20


@pytest.mark.parametrize(
    "inventado",
    [
        leido(("a 4 km", "distancia", 4, "km")),  # ese trozo no está en la frase
        leido(("algo barato", "distancia", 7, "km")),  # el trozo sí, pero la cifra no
        leido(("algo barato", "tamano", None, "ninguna"), mas_importante="distancia"),
    ],
)
def test_no_se_hace_caso_de_lo_que_no_dice_la_frase(inventado):
    lectura = lee_con_modelo("Busco algo barato", modelo(inventado))
    assert "distancia" not in lectura.cifras
    assert lectura.importa == {}


def test_la_unidad_manda_sobre_el_criterio():
    m = modelo(leido(("unos 6 km", "tamano", 6, "km")))
    assert lee_con_modelo("Pon unos 6 km", m).cifras == {"distancia": (6, "km")}


def test_lo_que_importa_mueve_los_pesos_y_lo_que_da_igual_no_filtra():
    r = busca("Sobre todo que sea grande; la pendiente me da igual", SIN_MODELO)
    assert r["pesos"]["pendiente"] == 0
    assert r["pesos"]["tamano"] > PESOS["tamano"]
    assert sum(r["pesos"].values()) == 100
    assert r["filtros"]["pendiente"] > FILTROS["pendiente"]


@pytest.mark.parametrize("mala", [500, "no soy JSON", {"nota": 100}, leido() | {"condiciones": 3}])
def test_si_el_modelo_falla_bastan_las_reglas(mala):
    r = busca("Más de 10 ha y llano", modelo(mala))
    assert r["autor"] == "reglas"
    assert r["filtros"] == FILTROS | {"tamano": 10, "pendiente": 3}


def test_una_cifra_disparatada_se_queda_en_el_limite():
    assert busca("Desde 900000 hectáreas", SIN_MODELO)["filtros"]["tamano"] == 1000


@pytest.mark.parametrize("m", [SIN_MODELO, modelo(leido())])
def test_si_no_habla_de_terrenos_no_cambia_nada(m):
    r = busca("Receta de lentejas", m)
    assert (r["entendido"], r["filtros"], r["pesos"]) == (False, FILTROS, PESOS)


def test_las_reglas_no_empeoran():
    def aciertos(frases):
        return sum(acierta(lee_con_reglas(frase), f, i) for frase, f, i in frases)

    assert aciertos(AJUSTE) >= 24
    assert aciertos(RESERVA) >= 21


# --- Explicación

FICHA = {
    "referencia": "19065E50300020",
    "nota": 89,
    "puntos": {"distancia": 41, "pendiente": 32, "tamano": 16},
    "distancia": 0.93,
    "pendiente": 0.98,
    "tamano": 16.57,
    "subestacion": {"nombre": "Fuentes de la Alcarria", "tension_kv": 400},
}
BUENO = (
    "La parcela está a solo 0,9 km de la subestación de Fuentes de la Alcarria y es casi llana. "
    "Su punto flojo es el tamaño: se aprovechan 16,6 ha y suma 16 de 20 puntos."
)


def test_el_modelo_recibe_los_datos_ya_escritos():
    assert datos(FICHA, PESOS).splitlines() == [
        "Nota: 89 de 100",
        "Punto fuerte: la pendiente, terreno casi llano con un 1,0 % de media. "
        "Suma 32 de 35 puntos",
        "Punto flojo: el tamaño, 16,6 ha aprovechables. Suma 16 de 20 puntos",
        "Lo demás: la distancia, a 0,9 km de la subestación de Fuentes de la Alcarria. "
        "Suma 41 de 45 puntos",
    ]


def test_un_texto_bueno_se_ensena_y_se_recuerda():
    m = modelo(BUENO)
    explicador = Explicador(m)
    r = explicador.explica(FICHA, PESOS)
    assert r["autor"] == "ia"
    assert r["texto"].startswith(BUENO)
    assert "400 kV suele reservarse para proyectos grandes" in r["texto"]  # lo añade el código
    assert explicador.explica(FICHA, PESOS) == r
    assert len(m.preguntas) == 1


@pytest.mark.parametrize(
    ("texto", "motivo"),
    [
        (BUENO.replace("16,6 ha", "18 ha"), "18 ha"),
        (BUENO.replace("16,6 ha", "16,6 %"), "16,6 %"),  # la cifra existe, pero no es eso
        (BUENO.replace("0,9 km", "900 metros"), "900"),
        (BUENO + " Es una inversión muy rentable.", "inversi"),
        (BUENO + " Tiene todos los permisos.", "permis"),
        (BUENO.replace("y suma 16", "y le resta 16"), "pierde los puntos que suma"),
        (BUENO * 3, "longitud"),
        ("Vale.", "longitud"),
        ("**Nota**\n" + BUENO, "formato"),
    ],
)
def test_no_pasa_un_texto_con_cosas_que_no_estan_en_los_datos(texto, motivo):
    assert motivo in pega(texto, datos(FICHA, PESOS))


def test_admite_las_unidades_con_todas_las_letras():
    texto = BUENO.replace("16,6 ha", "16,6 hectáreas").replace("0,9 km", "0,9 kilómetros")
    assert pega(texto, datos(FICHA, PESOS)) is None


def test_si_se_inventa_una_cifra_tiene_otra_oportunidad():
    m = modelo(BUENO.replace("16,6", "18"), BUENO)
    r = Explicador(m).explica(FICHA, PESOS)
    assert r["autor"] == "ia"
    assert r["texto"].startswith(BUENO)
    assert "18 ha" in m.preguntas[1][-1]  # se le dice qué estaba mal


def test_si_insiste_en_inventar_sale_la_plantilla():
    inventado = BUENO.replace("16,6", "18")
    explicador = Explicador(modelo(inventado, inventado, BUENO))
    r = explicador.explica(FICHA, PESOS)
    assert r["autor"] == "plantilla"
    assert r["texto"].startswith("Es un terreno casi llano a 0,9 km de la subestación de Fuentes")
    # No se queda con ella: a la siguiente vuelve a probar con el modelo
    assert explicador.explica(FICHA, PESOS)["autor"] == "ia"


def test_tras_un_fallo_el_modelo_descansa_y_luego_vuelve(monkeypatch):
    m = modelo(500, BUENO)
    explicador = Explicador(m)
    assert explicador.explica(FICHA, PESOS)["autor"] == "plantilla"
    assert explicador.explica(FICHA, PESOS)["autor"] == "plantilla"
    assert len(m.preguntas) == 1  # la segunda ni lo intenta: nadie espera dos veces
    monkeypatch.setattr("api.ia.REINTENTO", 0)
    assert explicador.explica(FICHA, PESOS)["autor"] == "ia"


@pytest.mark.parametrize("pesos", [PESOS, {"distancia": 0, "pendiente": 60, "tamano": 40}])
def test_la_plantilla_pasa_el_mismo_control_que_el_modelo(pesos):
    puntos = {k: round(FICHA["puntos"][k] / PESOS[k] * p) for k, p in pesos.items()}
    ficha = FICHA | {"puntos": puntos, "nota": sum(puntos.values())}
    assert pega(plantilla(ficha, pesos), datos(ficha, pesos)) is None


def test_un_criterio_que_no_cuenta_no_es_ni_fuerte_ni_flojo():
    pesos = {"distancia": 0, "pendiente": 60, "tamano": 40}
    ficha = FICHA | {"puntos": {"distancia": 0, "pendiente": 54, "tamano": 33}}
    lineas = datos(ficha, pesos).splitlines()
    assert [linea.split(",")[0] for linea in lineas[1:]] == [
        "Punto fuerte: la pendiente",
        "Punto flojo: el tamaño",
    ]


def test_sin_modelo_no_se_llama_a_nadie():
    assert Explicador(SIN_MODELO).explica(FICHA, PESOS)["autor"] == "plantilla"
    assert busca("llano", SIN_MODELO)["autor"] == "reglas"
