-- Lee los GeoJSON del repositorio (en WGS84) y los pasa a metros.
CREATE FUNCTION pg_temp.lee(fichero text) RETURNS TABLE (p jsonb, g geometry)
LANGUAGE sql AS $$
    SELECT f -> 'properties',
           ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(f -> 'geometry'), 4326), 25830)
    FROM jsonb_array_elements(pg_read_file('/datos/' || fichero)::jsonb -> 'features') AS f
$$;

-- Redondear coordenadas al guardar puede cruzar algún borde: se repara y se queda lo que es área.
INSERT INTO parcela
SELECT p ->> 'referencia', p ->> 'municipio', (p ->> 'poligono')::int, (p ->> 'parcela')::int,
       (p ->> 'superficie_ha')::real, (p ->> 'util_ha')::real,
       (p ->> 'pendiente')::real, (p ->> 'pendiente_p90')::real, p ->> 'uso',
       (p ->> 'bosque')::real, (p ->> 'construido')::real, (p ->> 'agua')::real,
       (p ->> 'protegido')::real, p ->> 'espacio',
       ST_Multi(ST_CollectionExtract(ST_MakeValid(g), 3))
FROM pg_temp.lee('parcelas.geojson');

INSERT INTO electricidad
SELECT p ->> 'osm', p ->> 'tipo', p ->> 'nombre', p ->> 'operador',
       (p ->> 'tension_kv')::int, (p ->> 'conecta')::boolean, ST_MakeValid(g)
FROM pg_temp.lee('osm.geojson')
WHERE p ->> 'tipo' <> 'municipio';

INSERT INTO municipio
SELECT p ->> 'nombre', ST_Multi(g)
FROM pg_temp.lee('osm.geojson')
WHERE p ->> 'tipo' = 'municipio';

CREATE INDEX ON parcela USING gist (geom);
CREATE INDEX ON electricidad USING gist (geom);
ANALYZE;
