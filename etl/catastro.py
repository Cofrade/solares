"""Parcelas del Catastro: descarga INSPIRE y limpieza."""

import re
from dataclasses import dataclass
from urllib.parse import quote

import geopandas as gpd
import pandas as pd

from .red import descarga
from .zona import BRUTO, METROS, MUNICIPIOS, Municipio

INDICE = "https://www.catastro.hacienda.gob.es/INSPIRE/CadastralParcels/{p}/ES.SDGC.CP.atom_{p}.xml"
# Rústica: municipio (5 cifras), sector (letra), polígono (3) y parcela (5)
RUSTICA = re.compile(r"^(\d{5})([A-Z])(\d{3})(\d{5})$")
DOMINIO_PUBLICO = 9000  # de ahí en adelante son caminos, arroyos y carreteras


@dataclass(frozen=True)
class Referencia:
    municipio: str
    sector: str
    poligono: int
    parcela: int

    @classmethod
    def lee(cls, texto: str) -> "Referencia | None":
        """None si no es rústica: las urbanas llevan otro formato."""
        m = RUSTICA.match(texto)
        return cls(m[1], m[2], int(m[3]), int(m[4])) if m else None

    @property
    def es_dominio_publico(self) -> bool:
        return self.parcela >= DOMINIO_PUBLICO


def _enlace(municipio: Municipio) -> tuple[str, str]:
    """Busca en el índice oficial la descarga del municipio y su fecha."""
    provincia = municipio.catastro[:2]
    fichero = descarga(INDICE.format(p=provincia), BRUTO / "catastro" / f"indice_{provincia}.xml")
    indice = fichero.read_text(encoding="latin1")
    url = re.search(rf'href="([^"]*/{municipio.catastro}-[^"]*\.zip)"', indice)
    if not url:
        raise LookupError(f"{municipio.nombre} no está en el índice del Catastro")
    fecha = re.search(r"<updated>([\d-]{10})", indice)
    return quote(url[1], safe=":/"), fecha[1] if fecha else ""


def lee(municipio: Municipio) -> tuple[gpd.GeoDataFrame, str]:
    url, fecha = _enlace(municipio)
    comprimido = descarga(url, BRUTO / "catastro" / f"{municipio.catastro}.zip")
    interno = f"A.ES.SDGC.CP.{municipio.catastro}.cadastralparcel.gml"
    parcelas = gpd.read_file(
        f"zip://{comprimido}!{interno}", columns=["nationalCadastralReference", "areaValue"]
    )
    parcelas = parcelas.rename(
        columns={"nationalCadastralReference": "referencia", "areaValue": "superficie_oficial"}
    ).to_crs(METROS)
    parcelas["municipio"] = municipio.nombre
    return parcelas[["referencia", "municipio", "superficie_oficial", "geometry"]], fecha


def limpia(parcelas: gpd.GeoDataFrame, minimo_ha: float) -> tuple[gpd.GeoDataFrame, dict]:
    """Deja las rústicas aprovechables por tamaño y cuenta cuántas caen en cada paso."""
    cuenta = {"descargadas": len(parcelas)}
    referencias = parcelas["referencia"].map(Referencia.lee)
    parcelas, referencias = parcelas[referencias.notna()], referencias.dropna()
    cuenta["rústicas"] = len(parcelas)

    privadas = ~referencias.map(lambda r: r.es_dominio_publico)
    parcelas, referencias = parcelas[privadas].copy(), referencias[privadas]
    cuenta["sin caminos ni arroyos"] = len(parcelas)

    parcelas["poligono"] = [r.poligono for r in referencias]
    parcelas["parcela"] = [r.parcela for r in referencias]
    parcelas["geometry"] = parcelas.geometry.make_valid()
    parcelas["superficie_ha"] = parcelas.area / 1e4
    parcelas = parcelas[parcelas["superficie_ha"] >= minimo_ha]
    cuenta[f"de {minimo_ha:g} ha o más"] = len(parcelas)
    return parcelas.sort_values("referencia", ignore_index=True), cuenta


def todas(minimo_ha: float) -> tuple[gpd.GeoDataFrame, dict, str]:
    leidas = [lee(m) for m in MUNICIPIOS]
    juntas = gpd.GeoDataFrame(pd.concat([p for p, _ in leidas], ignore_index=True), crs=METROS)
    limpias, cuenta = limpia(juntas, minimo_ha)
    return limpias, cuenta, max(fecha for _, fecha in leidas)
