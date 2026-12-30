-- Todo se guarda en EPSG:25830 (UTM 30N): así las distancias y superficies salen en metros.
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE municipio (
    nombre text PRIMARY KEY,
    geom   geometry(MultiPolygon, 25830) NOT NULL
);

CREATE TABLE parcela (
    referencia    text PRIMARY KEY CHECK (referencia ~ '^\d{5}[A-Z]\d{8}$'),
    municipio     text NOT NULL,
    poligono      int  NOT NULL,
    parcela       int  NOT NULL,
    superficie_ha real NOT NULL CHECK (superficie_ha > 0),
    util_ha       real NOT NULL CHECK (util_ha >= 0),
    pendiente     real,            -- media en %, solo de la parte aprovechable
    pendiente_p90 real,
    uso           text NOT NULL,
    bosque        real NOT NULL,   -- % de la parcela
    construido    real NOT NULL,
    agua          real NOT NULL,
    protegido     real NOT NULL,
    espacio       text,            -- nombre del espacio protegido
    geom          geometry(MultiPolygon, 25830) NOT NULL
);

CREATE TABLE electricidad (
    osm        text PRIMARY KEY,
    tipo       text NOT NULL CHECK (tipo IN ('subestación', 'planta solar')),
    nombre     text,
    operador   text,
    tension_kv int,
    conecta    boolean NOT NULL,   -- es de un operador de red y de 45 kV o más
    geom       geometry(Geometry, 25830) NOT NULL
);
