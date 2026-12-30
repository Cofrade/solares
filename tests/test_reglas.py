"""La nota, sin base de datos."""

import random

import pytest

from api.reglas import CRITERIOS, PESOS, ajusta, reparte

DISTANCIA, PENDIENTE, TAMANO = CRITERIOS


def test_los_pesos_de_partida_suman_100():
    assert sum(PESOS.values()) == 100


@pytest.mark.parametrize(
    ("criterio", "valor", "esperado"),
    [
        (DISTANCIA, 0, 45),
        (DISTANCIA, 2, 36),  # cada km resta 4,5
        (DISTANCIA, 10, 0),
        (DISTANCIA, 25, 0),  # nunca baja de cero
        (PENDIENTE, 0, 35),
        (PENDIENTE, 4, 21),  # cada 1 % resta 3,5
        (TAMANO, 5, 5),  # un punto por hectárea
        (TAMANO, 20, 20),
        (TAMANO, 300, 20),  # ni pasa del máximo
    ],
)
def test_puntos_a_mano(criterio, valor, esperado):
    assert criterio.puntos(valor, criterio.peso) == pytest.approx(esperado)


def test_filtros_como_maximo_o_como_minimo():
    assert DISTANCIA.cumple(8, 8) and not DISTANCIA.cumple(8.1, 8)
    assert TAMANO.cumple(5, 5) and not TAMANO.cumple(4.9, 5)


def test_las_partes_redondeadas_siempre_suman_la_nota():
    azar = random.Random(7)
    for _ in range(5000):
        partes = [azar.uniform(0, c.peso) for c in CRITERIOS]
        enteros = reparte(partes)
        assert sum(enteros) == round(sum(partes))
        assert all(abs(e - p) < 1 for e, p in zip(enteros, partes, strict=True))


@pytest.mark.parametrize("pesos", [(45, 35, 20), (1, 1, 1), (0, 0, 7), (33.3, 12.5, 90)])
def test_cualquier_reparto_de_pesos_acaba_sumando_100(pesos):
    ajustados = ajusta(dict(zip(PESOS, pesos, strict=True)))
    assert sum(ajustados.values()) == 100
    assert all(isinstance(p, int) and p >= 0 for p in ajustados.values())


def test_si_nada_cuenta_no_hay_nota():
    with pytest.raises(ValueError, match="contar"):
        ajusta(dict.fromkeys(PESOS, 0))
