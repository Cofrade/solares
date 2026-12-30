"""Las pruebas de la API usan la base de datos de verdad: `docker compose up -d --wait db`."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.app import app
from api.bd import URL


@pytest.fixture(scope="session")
def api():
    try:
        psycopg.connect(URL, connect_timeout=3).close()
    except psycopg.OperationalError:
        pytest.exit("Falta la base de datos: docker compose up -d --wait db", returncode=1)
    with TestClient(app) as cliente:
        yield cliente


@pytest.fixture(scope="session")
def bd(api):
    from api.bd import piscina

    with piscina.connection() as con:
        yield con
