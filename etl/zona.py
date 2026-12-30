"""Qué municipios se estudian y en qué coordenadas se mide."""

from dataclasses import dataclass
from pathlib import Path

METROS = 25830  # ETRS89 / UTM 30N, para medir distancias y superficies
GRADOS = 4326  # WGS84, para guardar y pintar
MALLA = 5  # lado de cada celda, en metros

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
BRUTO = DATOS / "bruto"  # descargas originales: no se publican


@dataclass(frozen=True)
class Municipio:
    nombre: str
    catastro: str  # ojo: el Catastro no usa los códigos del INE
    ine: str


MUNICIPIOS = (
    Municipio("Brihuega", catastro="19065", ine="19053"),
    Municipio("Torija", catastro="19331", ine="19274"),
)
