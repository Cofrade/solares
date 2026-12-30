"""Rutas de la API y, si está compilada, la web."""

import hashlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as EnRuta
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from . import bd
from .busqueda import busca
from .explicacion import Explicador
from .ia import Modelo
from .reglas import CRITERIOS, FILTROS, PESOS, ajusta

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "web" / "dist"
Referencia = Annotated[str, EnRuta(pattern=r"^\d{5}[A-Z]\d{8}$")]


class Pesos(BaseModel):
    """Cuánto cuenta cada criterio. Se admite cualquier reparto y se ajusta a 100."""

    peso_distancia: float = Query(PESOS["distancia"], ge=0, le=100)
    peso_pendiente: float = Query(PESOS["pendiente"], ge=0, le=100)
    peso_tamano: float = Query(PESOS["tamano"], ge=0, le=100)

    @model_validator(mode="after")
    def alguno_cuenta(self) -> "Pesos":
        if self.peso_distancia + self.peso_pendiente + self.peso_tamano <= 0:
            raise ValueError("Algún criterio tiene que contar")
        return self

    def pesos(self) -> dict[str, int]:
        return ajusta({c.clave: getattr(self, f"peso_{c.clave}") for c in CRITERIOS})


class Consulta(Pesos):
    distancia: float = Query(FILTROS["distancia"], gt=0, le=100, description="km como mucho")
    pendiente: float = Query(FILTROS["pendiente"], gt=0, le=100, description="% como mucho")
    tamano: float = Query(FILTROS["tamano"], ge=0, le=10_000, description="ha como poco")

    def filtros(self) -> dict[str, float]:
        return {c.clave: getattr(self, c.clave) for c in CRITERIOS}


class Frase(BaseModel):
    texto: str = Field(min_length=1, max_length=200)


@asynccontextmanager
async def vida(app: FastAPI) -> AsyncIterator[None]:
    await run_in_threadpool(bd.piscina.open, wait=True, timeout=60)
    # El mapa y el contexto no cambian mientras la API está en marcha
    app.state.mapa = (await run_in_threadpool(bd.mapa)).encode()
    contexto = json.loads(await run_in_threadpool(bd.contexto))
    resumen = json.loads((RAIZ / "datos" / "resumen.json").read_text(encoding="utf-8"))
    app.state.contexto = {
        **contexto,
        "datos": resumen,
        "criterios": [asdict(c) | {"menos_es_mejor": c.cuanto_menos_mejor} for c in CRITERIOS],
    }
    app.state.modelo = Modelo.del_entorno()
    app.state.explicador = Explicador(app.state.modelo)
    yield
    bd.piscina.close()


app = FastAPI(title="Solares", version="0.1.0", lifespan=vida)
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)


@app.get("/salud", include_in_schema=False)
def salud() -> dict:
    with bd.piscina.connection() as con:
        con.execute("SELECT 1")
    return {"estado": "bien"}


@app.get("/api/contexto")
def contexto(peticion: Request) -> dict:
    """Criterios, municipios, subestaciones y de cuándo son los datos."""
    return peticion.app.state.contexto


@app.get("/api/mapa")
def mapa(peticion: Request) -> Response:
    """Todas las parcelas estudiadas, en GeoJSON. También las descartadas, con su motivo."""
    capa: bytes = peticion.app.state.mapa
    etiqueta = f'"{hashlib.sha256(capa).hexdigest()[:16]}"'
    cabeceras = {"ETag": etiqueta, "Cache-Control": "no-cache"}
    if peticion.headers.get("if-none-match", "").removeprefix("W/") == etiqueta:
        return Response(status_code=304, headers=cabeceras)
    return Response(capa, media_type="application/geo+json", headers=cabeceras)


@app.get("/api/ranking")
def ranking(consulta: Annotated[Consulta, Query()]) -> dict:
    """Las parcelas que cumplen los filtros, de mayor a menor nota."""
    pesos = consulta.pesos()
    parcelas = bd.ranking(consulta.filtros(), pesos)
    return {"pesos": pesos, "total": len(parcelas), "parcelas": parcelas}


@app.get("/api/parcelas/{referencia}")
def ficha(referencia: Referencia, consulta: Annotated[Pesos, Query()]) -> dict:
    """Los datos de una parcela y de dónde sale su nota."""
    parcela = bd.ficha(referencia, consulta.pesos())
    if parcela is None:
        raise HTTPException(404, "Esa parcela no está entre las estudiadas")
    return parcela


@app.get("/api/parcelas/{referencia}/explicacion")
def explicacion(
    peticion: Request, referencia: Referencia, consulta: Annotated[Pesos, Query()]
) -> dict:
    """La nota contada en un par de frases. No cambia ningún número: solo los pone en palabras."""
    parcela = bd.ficha(referencia, consulta.pesos())
    if parcela is None or parcela["nota"] is None:
        raise HTTPException(404, "Esa parcela no tiene nota que explicar")
    return peticion.app.state.explicador.explica(parcela, consulta.pesos())


@app.post("/api/busqueda")
def busqueda(peticion: Request, frase: Frase) -> dict:
    """Pasa una frase como «llano y cerca de la red» a filtros y pesos."""
    return busca(frase.texto, peticion.app.state.modelo)


if WEB.is_dir():
    app.mount("/", StaticFiles(directory=WEB, html=True))
