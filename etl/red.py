"""Descargas con reintentos y copia en disco, para no pedir dos veces lo mismo."""

import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

CLIENTE = httpx.Client(
    timeout=httpx.Timeout(20, read=90),
    follow_redirects=True,
    headers={"User-Agent": "solares-etl/0.1"},
)


def descarga(
    url: str,
    destino: Path,
    *,
    datos: dict | None = None,
    valida: Callable[[bytes], bool] = bool,
    intentos: int = 5,
) -> Path:
    """Guarda la respuesta en `destino`. Si ya está, no vuelve a pedirla."""
    if destino.exists():
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    fallo: Exception | None = None
    for intento in range(intentos):
        if intento:
            time.sleep(2**intento)
        try:
            r = CLIENTE.post(url, data=datos) if datos else CLIENTE.get(url)
            r.raise_for_status()
            if not valida(r.content):
                raise ValueError(f"respuesta inesperada: {r.content[:200]!r}")
        except (httpx.HTTPError, ValueError) as e:
            fallo = e
            continue
        # Se escribe aparte y se renombra: un corte a medias no deja un fichero roto
        temporal = destino.with_suffix(destino.suffix + ".parte")
        temporal.write_bytes(r.content)
        temporal.replace(destino)
        return destino
    raise RuntimeError(f"No se pudo descargar {url}") from fallo


def en_paralelo[T, R](tarea: Callable[[T], R], cosas: Iterable[T], a_la_vez: int = 4) -> list[R]:
    """Pocas a la vez: son servicios públicos y con más se saturan."""
    with ThreadPoolExecutor(a_la_vez) as grupo:
        return list(grupo.map(tarea, cosas))
