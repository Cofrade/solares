FROM node:26-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web .
RUN npm run build

FROM python:3.13-slim AS base
WORKDIR /srv
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
COPY pyproject.toml uv.lock ./

# Solo para rehacer `datos/` desde las fuentes: docker compose run --rm datos
FROM base AS datos
# La necesita rasterio y la imagen «slim» no la trae
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*
RUN uv export --locked --no-dev --group datos --no-hashes -o requisitos.txt -q \
    && uv pip install --system --no-cache -r requisitos.txt
COPY etl etl
CMD ["python", "-m", "etl"]

FROM base AS app
RUN uv export --locked --no-dev --no-hashes -o requisitos.txt -q \
    && uv pip install --system --no-cache -r requisitos.txt
COPY api api
COPY datos/resumen.json datos/
COPY --from=web /web/dist web/dist
RUN useradd --create-home solares
USER solares
EXPOSE 8095
CMD ["uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8095", "--no-access-log"]
