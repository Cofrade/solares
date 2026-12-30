"""La IA con un modelo de mentira: qué se le pide, qué se acepta y qué pasa cuando falla."""

import json

import httpx
import pytest

from api.busqueda import busca, lee_con_reglas
from api.explicacion import Explicador, datos, pega, plantilla
from api.ia import Modelo
from api.reglas import FILTROS, PESOS
from evaluacion.__main__ import acierta
from evaluacion.frases import FRASES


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


def formulario(**cambios) -> dict:
    vacio = {"habla_de_terrenos": True}
    for criterio, unidad in (("distancia", "km"), ("pendiente", "%"), ("tamano", "ha")):
        vacio |= {
            f"{criterio}_cifra": None,
            f"{criterio}_unidad": unidad,
            f"{criterio}_importa": "normal",
        }
    return vacio | cambios


# --- Búsqueda


def test_el_modelo_lee_y_el_codigo_convierte():
    m = modelo(formulario(tamano_cifra=5, tamano_unidad="MW", pendiente_cifra=3))
    r = busca("Una planta de 5 megas en un sitio llano", m)
    assert m.preguntas[0][1] == "Una planta de 5 megas en un sitio llano"
    assert r["filtros"] == FILTROS | {"tamano": 10, "pendiente": 3}  # 2 ha por MW
    assert r["pesos"] == PESOS
    assert r["autor"] == "ia"
    assert r["resumen"] == "Hasta un 3 % de pendiente, desde 10 ha."


def test_lo_que_importa_mueve_los_pesos_y_lo_que_da_igual_no_filtra():
    m = modelo(formulario(pendiente_importa="nada", tamano_importa="mucho", tamano_cifra=30))
    r = busca("Muy grande; la cuesta me da igual", m)
    assert r["pesos"]["pendiente"] == 0
    assert r["pesos"]["tamano"] > PESOS["tamano"]
    assert sum(r["pesos"].values()) == 100
    assert r["filtros"]["pendiente"] > FILTROS["pendiente"]


@pytest.mark.parametrize(
    "mala",
    [
        500,
        "no soy JSON",
        {"nota": 100},
        formulario(tamano_unidad="fanegas", tamano_cifra=3),
    ],
)
def test_si_el_modelo_falla_leen_las_reglas(mala):
    r = busca("Más de 10 ha y llano", modelo(mala))
    assert r["autor"] == "reglas"
    assert r["filtros"] == FILTROS | {"tamano": 10, "pendiente": 3}


def test_una_cifra_disparatada_se_queda_en_el_limite():
    r = busca("mil millones de hectáreas", modelo(formulario(tamano_cifra=1e9)))
    assert r["filtros"]["tamano"] == 1000


def test_si_no_habla_de_terrenos_no_cambia_nada():
    r = busca("Receta de lentejas", modelo(formulario(habla_de_terrenos=False, tamano_cifra=9)))
    assert (r["entendido"], r["filtros"], r["pesos"]) == (False, FILTROS, PESOS)


def test_las_reglas_no_empeoran():
    aciertos = sum(acierta(lee_con_reglas(frase), f, i) for frase, f, i in FRASES)
    assert aciertos >= 21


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
        "Distancia: a 0,9 km de la subestación de Fuentes de la Alcarria, 41 de 45 puntos",
        "Pendiente media: 1,0 % (casi llana), 32 de 35 puntos",
        "Tamaño aprovechable: 16,6 ha, 16 de 20 puntos",
        "Punto fuerte: la pendiente",
        "Punto flojo: el tamaño",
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
    assert "18 ha" in m.preguntas[1][1]  # se le dice qué estaba mal


def test_si_insiste_en_inventar_sale_la_plantilla():
    inventado = BUENO.replace("16,6", "18")
    explicador = Explicador(modelo(inventado, inventado, BUENO))
    r = explicador.explica(FICHA, PESOS)
    assert r["autor"] == "plantilla"
    assert r["texto"].startswith("Es casi llana y está a 0,9 km de la subestación de Fuentes")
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
    assert lineas[1].endswith("ahora no cuenta")
    assert lineas[-2:] == ["Punto fuerte: la pendiente", "Punto flojo: el tamaño"]


def test_sin_modelo_no_se_llama_a_nadie():
    assert Explicador(SIN_MODELO).explica(FICHA, PESOS)["autor"] == "plantilla"
    assert busca("llano", SIN_MODELO)["autor"] == "reglas"
