"""Cliente mínimo para un modelo de lenguaje.

Habla el protocolo de OpenAI, que también entiende Ollama. Así vale un modelo gratuito en el propio
ordenador o cualquier proveedor con clave, y si no hay ninguno el programa funciona igual.
"""

import json
import logging
import os
import time
from collections.abc import Sequence

import httpx

log = logging.getLogger("solares.ia")
ESPERA = 30  # segundos; la primera respuesta tiene que cargar el modelo en memoria
REINTENTO = 30  # segundos hasta volver a probar, si no había modelo o ha fallado


class SinModelo(Exception):
    """No hay modelo, no contesta o contesta algo que no sirve."""


class Modelo:
    def __init__(
        self,
        url: str | None,
        nombre: str | None,
        clave: str | None = None,
        espera: float = ESPERA,
        transporte: httpx.BaseTransport | None = None,
    ) -> None:
        self.nombre = nombre if url else None
        self._visto: bool | None = None
        self._mirado = -float("inf")
        self._http = httpx.Client(
            base_url=(url or "http://sin-modelo").rstrip("/") + "/",
            headers={"Authorization": f"Bearer {clave}"} if clave else {},
            timeout=httpx.Timeout(espera, connect=1.5),
            transport=transporte,
        )

    @classmethod
    def del_entorno(cls, espera: float = ESPERA) -> "Modelo":
        url, nombre, clave = (os.environ.get(f"IA_{x}") for x in ("URL", "MODELO", "CLAVE"))
        return cls(url, nombre, clave, espera)

    def disponible(self) -> bool:
        """Si el modelo está instalado y responde. Se recuerda un rato para no preguntar siempre."""
        if not self.nombre:
            return False
        if self._visto or time.monotonic() - self._mirado < REINTENTO:
            return bool(self._visto)
        self._mirado = time.monotonic()
        try:
            r = self._http.get("models", timeout=3)
            r.raise_for_status()
            self._visto = self.nombre in {m["id"] for m in r.json()["data"]}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            self._visto = False
        log.info("Modelo %s: %s", self.nombre, "listo" if self._visto else "no disponible")
        return self._visto

    def responde(
        self,
        instrucciones: str,
        mensaje: str,
        esquema: dict | None = None,
        ejemplos: Sequence[tuple[str, str]] = (),
    ) -> str:
        if not self.disponible():
            raise SinModelo("No hay modelo")
        cuerpo = {
            "model": self.nombre,
            "messages": [
                {"role": "system", "content": instrucciones},
                *(
                    {"role": quien, "content": texto}
                    for ejemplo in ejemplos
                    for quien, texto in zip(("user", "assistant"), ejemplo, strict=True)
                ),
                {"role": "user", "content": mensaje},
            ],
            "temperature": 0,  # la misma pregunta, la misma respuesta
            "seed": 1,
            "max_tokens": 400,
        }
        if esquema:
            cuerpo["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "respuesta", "strict": True, "schema": esquema},
            }
        try:
            r = self._http.post("chat/completions", json=cuerpo)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip()
        except (httpx.HTTPError, ValueError, KeyError, IndexError, AttributeError) as e:
            # Se le deja descansar: mientras tanto se responde sin él, y al momento
            self._visto, self._mirado = False, time.monotonic()
            raise SinModelo(f"El modelo ha fallado: {e!r}") from e

    def responde_json(
        self,
        instrucciones: str,
        mensaje: str,
        esquema: dict,
        ejemplos: Sequence[tuple[str, dict]] = (),
    ) -> dict:
        turnos = [(pide, json.dumps(da, ensure_ascii=False)) for pide, da in ejemplos]
        texto = self.responde(instrucciones, mensaje, esquema, turnos)
        try:
            datos = json.loads(texto)
        except json.JSONDecodeError as e:
            raise SinModelo("El modelo no ha devuelto JSON") from e
        if not isinstance(datos, dict) or not set(esquema["required"]) <= datos.keys():
            raise SinModelo("Al JSON del modelo le faltan campos")
        return datos
