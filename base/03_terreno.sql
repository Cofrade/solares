-- Una fila por parcela con todo lo que se puntúa, ya calculado.
-- La distancia se mide aquí y no en el ETL: así los datos de OpenStreetMap (ODbL) quedan en su
-- propio fichero, sin mezclarse con los del Catastro.
CREATE MATERIALIZED VIEW terreno AS
WITH medido AS (
    SELECT p.*,
           s.osm AS subestacion,
           s.metros / 1000 AS distancia_km,
           ST_ShortestLine(p.geom, s.geom) AS enlace,
           coalesce(o.fraccion, 0) AS ocupado
    FROM parcela p
    -- Vecino más cercano: el índice GiST evita comparar cada parcela con todas las subestaciones
    CROSS JOIN LATERAL (
        SELECT e.osm, e.geom, p.geom <-> e.geom AS metros
        FROM electricidad e
        WHERE e.conecta
        ORDER BY p.geom <-> e.geom
        LIMIT 1
    ) s
    -- Parte de la parcela donde ya hay paneles o una subestación, sea de quien sea
    LEFT JOIN LATERAL (
        SELECT ST_Area(ST_Intersection(p.geom, ST_Union(e.geom))) / ST_Area(p.geom) AS fraccion
        FROM electricidad e
        WHERE ST_Intersects(p.geom, e.geom) AND ST_Dimension(e.geom) = 2
    ) o ON true
)
SELECT referencia, municipio, poligono, parcela, superficie_ha,
       greatest(util_ha - superficie_ha * ocupado, 0)::real AS util_ha,
       pendiente, pendiente_p90, uso, subestacion, distancia_km::real AS distancia_km,
       round((ocupado * 100)::numeric, 1)::real AS ocupado,
       bosque, construido, agua, protegido, espacio,
       -- Si se aprovecha menos de la mitad, fuera, y se guarda el motivo principal
       CASE WHEN greatest(util_ha - superficie_ha * ocupado, 0) < superficie_ha / 2
              OR util_ha - superficie_ha * ocupado < 1 OR pendiente IS NULL THEN
           CASE greatest(protegido, bosque, ocupado * 100, construido, agua)
               WHEN protegido     THEN 'espacio protegido'
               WHEN bosque        THEN 'bosque'
               WHEN ocupado * 100 THEN 'ya tiene instalaciones eléctricas'
               WHEN construido    THEN 'suelo construido'
               ELSE 'agua'
           END
       END AS descarte,
       geom, enlace
FROM medido;

CREATE UNIQUE INDEX ON terreno (referencia);
CREATE INDEX ON terreno USING gist (geom);
ANALYZE terreno;
