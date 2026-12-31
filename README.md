<img src="docs/cabecera.webp" width="100%" alt="Los campos de la Alcarria de noche, vistos desde arriba y dibujados con letras. Una luz los recorre y pone nota a cada parcela. La de 89 se enciende, le brotan paneles y la energía viaja 0,9 km hasta la subestación, que enciende el letrero.">

# Solares

[![Pruebas](https://github.com/Cofrade/solares/actions/workflows/pruebas.yml/badge.svg)](https://github.com/Cofrade/solares/actions/workflows/pruebas.yml)

Buscador de terrenos para placas solares en Brihuega y Torija (Guadalajara). Puntúa 4.641 parcelas reales con datos abiertos, explica cada nota y permite bajar a ver el sitio.

![Se escribe «Para 8 megas, cerca de la red», la lista y el mapa se quedan con las parcelas que cumplen, se elige la primera y la cámara baja del cielo hasta ella, con paneles de ejemplo y la subestación al fondo.](docs/recorrido.webp)

## Cómo probarlo

Solo hace falta Docker:

```bash
git clone https://github.com/Cofrade/solares.git
cd solares
docker compose up --build
```

Abre http://localhost:8095. La primera vez tarda unos minutos, mientras Docker descarga las imágenes; después, unos segundos. Los datos vienen en el repositorio y no hace falta ninguna clave.

La IA es opcional y gratuita. Si tienes [Ollama](https://ollama.com), la aplicación lo encuentra sola:

```bash
ollama pull qwen2.5:7b
```

Sin él, la búsqueda se queda en lo que entienden las reglas y la explicación sale de una plantilla. Para usar otro proveedor compatible con OpenAI, copia `.env.example` en `.env`.

## Qué hace

- **Ordena** las parcelas por una nota de 0 a 100. Lo que cuenta cada criterio se cambia arrastrando la cabecera de la lista.
- **Filtra** por distancia a una subestación, pendiente y tamaño. Las barras de cada mando enseñan cuántas parcelas hay en cada valor.
- **Entiende frases** como «para 5 megas, sobre todo que sea llano» y coloca los filtros y los pesos.
- **Explica** de dónde sale cada nota, en dos frases y con sus cifras.
- **Baja a la parcela**, con el relieve y la foto aérea del IGN y paneles de ejemplo a escala.

![La ficha de la mejor parcela: 89 puntos, el desglose por criterio, la explicación y la línea hasta la subestación](docs/ficha.webp)

## Cómo se calcula la nota

| Criterio | Puntos | Regla | Por qué |
|---|---:|---|---|
| Distancia a la subestación | 45 | Cada km resta 4,5 | Cada km de línea aérea cuesta entre 104.000 y 196.000 € ([BOE](https://www.boe.es/buscar/act.php?id=BOE-A-2015-13488)) |
| Pendiente media | 35 | Cada 1 % resta 3,5 | Los seguidores solares admiten entre un 10 y un 20 %, según el modelo ([Terrasmart](https://www.terrasmart.com/wp-content/uploads/2024/01/Case-Study-Slope-Advantages.pdf)) |
| Tamaño aprovechable | 20 | 1 punto por hectárea, hasta 20 | 20 ha dan para unos 10 MW ([Ministerio de Agricultura](https://www.mapa.gob.es/es/ministerio/servicios/analisis-y-prospectiva/ayp_37_parquefotovoltaico_tcm30-686336.pdf)) |

El tamaño aprovechable es lo que queda al quitar bosque, suelo construido, agua, espacios protegidos e instalaciones eléctricas. Si queda menos de la mitad de la parcela, o menos de una hectárea, no se puntúa: les pasa a 724 de las 4.641, y la ficha dice por qué.

Los pesos son un punto de partida razonado, no una norma. Por eso están a la vista y se pueden mover.

## Cómo está hecho

```mermaid
flowchart LR
    F[Catastro, IGN,<br>MITECO y OSM] -->|GeoPandas<br>y rejilla de 5 m| G["datos/*.geojson"]
    G -->|al arrancar| D[(PostGIS)]
    D -->|nota en SQL| A[API<br>FastAPI] --> W[Web<br>React y MapLibre]
    A <-->|lee frases<br>y redacta| M[Modelo local<br>opcional]
```

| Carpeta | Contenido |
|---|---|
| `etl/` | Descarga, limpieza y medidas de cada parcela |
| `base/` | Tablas, carga y la vista con todo lo que se puntúa |
| `api/reglas.py` | Los criterios de la nota, en un solo sitio |
| `api/busqueda.py` | De una frase a filtros y pesos |
| `api/explicacion.py` | La explicación y el control de sus cifras |
| `evaluacion/` | Las frases con las que se mide la IA |
| `web/` | La interfaz y su recorrido automático |

## Decisiones

- **La IA no toca la nota.** El modelo recibe números ya calculados y solo los redacta. Antes de enseñar su texto se comprueba que cada cifra esté en los datos y con su unidad. Si inventa algo, tiene otra oportunidad; si insiste, sale la plantilla.
- **Las reglas leen primero y el modelo completa.** Una cifra con su unidad la entiende una expresión regular, al momento y sin fallar. El modelo se ocupa de lo demás, y solo se le hace caso si lo que dice haber leído está en la frase.
- **La nota se calcula en SQL y en un solo sitio.** La ficha y la lista la calculaban por separado y, en algún «,5», redondeaban distinto. Lo cazó una prueba.
- **La pendiente se mide sobre 25 metros, no sobre 5.** El láser tiene unos centímetros de ruido, y entre celdas de 5 metros eso ya parece una cuesta.
- **Solo cuentan las subestaciones de la red.** La más cercana para casi un tercio de la zona era la de un almacén de gas, donde no se puede conectar nadie.
- **La distancia sale de PostGIS, no del ETL.** Los datos de OpenStreetMap obligan a compartir con su licencia lo que se mezcle con ellos. Van en su propio fichero y se cruzan al arrancar.
- **La base de datos se crea de cero en cada arranque.** Son 6 MB y tarda unos segundos. No hay migraciones ni nada que se quede a medias.

## La IA, medida

Con 24 frases escritas antes de afinar y sin tocar nada después de verlas:

| | Frases bien leídas |
|---|---:|
| Solo reglas | 21 de 24 |
| `qwen2.5:7b` con las reglas | 24 de 24 |

La primera versión del modelo acertaba 7 de 26, bastante menos que las reglas. Le pedía rellenar un formulario con todos los criterios, y se inventaba los que la frase no decía. Ahora apunta solo las condiciones que ve.

Las 20 explicaciones de la prueba pasan el control. Al leerlas encontré una con la cifra bien y el sentido al revés, «le resta 3 de 20 puntos», así que el control también busca eso. Son pocas frases y las he escrito yo: sirven para comparar versiones, no para presumir de porcentaje.

Para repetirlo, con la base de datos en marcha: `uv run python -m evaluacion`.

## Pruebas

Las de Python usan un PostGIS de verdad con los datos del repositorio, y un modelo de mentira que falla, inventa cifras o se sale del formulario. Las del navegador recorren la aplicación en ordenador y en móvil: filtran, cambian pesos, buscan, eligen en el mapa y bajan a una parcela, también con el relieve llegando tarde o sin conexión con el IGN. Ahí el IGN es de mentira, para que el resultado no dependa de sus servidores. GitHub Actions las pasa todas en cada cambio.

```bash
docker compose up -d --wait db && uv run --all-groups pytest
docker compose up -d --build --wait && cd web && npm ci && npx playwright install chromium && npm run e2e
```

## Límites

- La distancia es en línea recta y no dice si la subestación tiene capacidad libre. Es lo primero que habría que añadir.
- La subestación más cercana a las mejores parcelas es de 400 kV, que suele reservarse para proyectos grandes. La aplicación lo avisa, pero no agrupa parcelas vecinas.
- No mira el planeamiento urbanístico, la propiedad, los accesos ni las servidumbres.
- El uso del suelo es de 2017, y OpenStreetMap puede tener huecos.
- Son dos municipios. El programa admite más, se añaden en `etl/zona.py`, pero solo lo he probado con estos.

## Datos y licencias

| Dato | Fuente | Licencia |
|---|---|---|
| Parcelas | Dirección General del Catastro, agosto de 2026 | [Condiciones del Catastro](https://www.catastro.hacienda.gob.es/webinspire/documentos/Licencia.pdf) |
| Relieve, uso del suelo (SIOSE), mapa base y foto aérea (PNOA) | Instituto Geográfico Nacional | CC BY 4.0 [scne.es](https://www.scne.es) |
| Red Natura 2000 y espacios naturales, 2025 | Ministerio para la Transición Ecológica (MITECO) | [Uso libre citando la fuente](https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html) |
| Subestaciones, plantas y límites municipales | © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright) | ODbL |

`datos/parcelas.geojson` es una obra derivada: los contornos están simplificados y las medidas se han calculado aquí. No es cartografía catastral ni tiene validez oficial. `datos/osm.geojson` se comparte con licencia ODbL.

Para rehacer los datos desde las fuentes, `docker compose run --rm datos`. La primera vez descarga unos 770 MB.
