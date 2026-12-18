# Guía en español

image-archive reúne fotografías de museos, bibliotecas y archivos en una sola
tabla, deja claros sus derechos, mide las imágenes y describe las
colecciones.

## Instalación

```bash
pip install image-archive
pip install "image-archive[notebook,people]"  # con gráficos y caras
pip install "image-archive[app]"  # image-archive studio: image-archive app
```

## Primeros pasos

```python
import image_archive as ia

# Los archivos piden que quien descarga se identifique: un correo o una web.
ia.configure(contact="https://tu-proyecto.example", cache="~/.cache/image-archive")

fotos = ia.example()                  # 20 fotografías de dominio público, sin conexión
fotos[["title", "photographer", "date_text", "process", "reuse"]]
```

Cada fila es una fotografía, con 82 columnas comunes: título, autor, fechas
interpretadas (`date_start`, `date_end`), proceso fotográfico enlazado al
Getty AAT, lugar, derechos (`reuse`: `open`, `attribution`,
`non_commercial`, `restricted` o `unknown`) y de dónde y cuándo se obtuvo
(`request_url`, `retrieved_at`). `ia.schema()` describe todas.

## Obtener fotografías

| Fuente | Cómo |
| --- | --- |
| The Met, Art Institute of Chicago, Cleveland, Getty, Europeana, Smithsonian, Wikimedia Commons | `ia.search("met", "daguerrotipo")` |
| Colecciones completas de The Met, MoMA, Cleveland y la National Gallery of Art | `ia.bulk("nga")` |
| Cualquier manifiesto o colección IIIF | `ia.read_iiif(url)` |
| Cualquier repositorio OAI-PMH (bibliotecas digitales) | `ia.harvest(url, set="fotografia")` |
| World Press Photo y webs con schema.org u Open Graph | `ia.web("world_press_photo", years=[2025], contact=..., legal_basis=...)` |
| Premiados (World Press Photo, IPA, Pulitzer, Premio Nacional de Fotografía...) y agencias (Magnum, AP, AFP...) | `ia.awards("premio_nacional_fotografia")`, `ia.members("magnum")` |
| Rijksmuseum, Internet Archive, DPLA | `ia.search("rijksmuseum", "Ed van der Elsken")` |
| Biblioteca Virtual del Patrimonio Bibliográfico | `ia.harvest("bvpb", set=...)` |
| Ganadores de World Press Photo, los Pulitzer de fotografía y Pictures of the Year | `ia.winners("pulitzer_feature_photography")` |
| Una carpeta propia, con EXIF y un CSV de metadatos | `ia.read_folder("carpeta")` |

Las fotografías de Magnum, Getty Images o IPA no se pueden descargar: no
tienen API pública abierta y sus condiciones lo prohíben. Sí se obtienen sus
fotógrafos y premiados desde Wikidata, para buscarlos después en los museos.
Quien tenga clave de cliente de Getty Images puede buscar metadatos con su
API: `ia.search("getty_images", ..., key=...)`.

## Derechos y uso responsable

Las imágenes que no son abiertas solo se analizan si se indica una base
legal, y solo en memoria:

```python
base = "Minería de textos y datos con fines de investigación científica (Directiva UE 2019/790, art. 3)"
medidas = ia.features(fotos, legal_basis=base)
```

Las peticiones se identifican, esperan entre una y otra, y respetan
robots.txt y las reservas de minería de textos y datos (`ia.site_policy(url)`).

## Medir las imágenes

| Función | Qué mide |
| --- | --- |
| `features()` | tono, contraste, color, paleta, nitidez, composición |
| `qc()` | foco, movimiento, exposición |
| `vis()` | saliencia, equilibrio, desorden visual, armonía de color |
| `photo()` | clave tonal, zonas de Ansel Adams, profundidad de campo |
| `duplicates(robust=True, verify=True)` | la misma imagen en varios archivos, aunque esté recortada, girada o enmarcada |
| `photo_people()` | caras detectadas (nunca identificadas) y escala del plano |
| `embed()` | vectores CLIP: buscar por texto, imágenes parecidas, grupos |

## Analizar colecciones

```python
ia.composition(fotos).process_timeline                 # cuándo aparece cada proceso
ia.representation(fotos, attribute="gender").by_group  # con intervalos de Wilson
ia.openness(fotos).public_domain_gap                   # dominio público no marcado como abierto
ia.compare_features(fotos, medidas, by="source", ci="bootstrap")
ia.text(fotos, by="source", lang=["es", "en"])         # palabras frecuentes, características y temas
ia.fill_places(fotos)                                  # país y continente
ia.geocode(fotos)                                      # coordenadas desde Wikidata
ia.link_makers(fotos)                                  # autores enlazados a Wikidata, con puntuación
```

## Concursos de fotoperiodismo

```python
import pandas as pd
premios = pd.concat([ia.winners(c) for c in ("pulitzer_photography", "pulitzer_feature_photography",
                                             "pulitzer_breaking_news_photography")])
ia.contest_summary(premios, by="decade")   # concentración entre medios, agencias, premios a plantillas
```

## Codificar y medir la fiabilidad

```python
libro = ia.codebook({"escena": {"question": "¿Qué escena se ve?",
                                "categories": ["conflicto", "protesta", "vida cotidiana", "otra"]}})
muestra = ia.stratified_sample(fotos, by="decade", n=200)       # con pesos de diseño
ia.coding_sheet(muestra, libro, "codificador_a.csv", coder="A")
codigos = ia.read_codes(["codificador_a.csv", "codificador_b.csv"], book=libro)
ia.reliability(codigos, book=libro)                             # alfa de Krippendorff con intervalo
```

## Estadística

```python
ia.mann_kendall(serie)              # tendencia y pendiente de Sen
ia.change_points(serie)             # periodos, elegidos por BIC
ia.cramers_v(x, y); ia.cohens_d(a, b); ia.adjust_pvalues(p, "holm")
ia.regress("color ~ decada + C(fuente)", datos, cluster="fuente")   # con "image-archive[stats]"
```

## Escribir el artículo

```python
print(ia.methods_text(fotos, sample=muestra, reliability=fiab, language="es"))  # sección de métodos
ia.bibliography(fotos, uses=["reliability", "trend"], file="referencias.bib")
ia.quarto_project("articulo", title="Un siglo de procesos", language="es")
```

## Leer lo que muestran las imágenes

```python
ia.ocr(fotos, lang="spa")                   # texto en las imágenes
ia.describe(fotos, legal_basis=base)        # descripción con un modelo; no adivina rasgos personales
ia.tag(fotos)                               # etiquetas con CLIP
```

## Colecciones grandes

```python
ia.to_duckdb("estudio.duckdb", fotos=fotos, medidas=medidas)
ia.sql("SELECT institution, count(*) FROM fotos GROUP BY 1", database="estudio.duckdb")
```

## Compartir los resultados

```python
ia.report(fotos, "informe.html", features=medidas)     # informe completo en un solo archivo
ia.explore(fotos, "mapa.html", measures=medidas)       # mapa interactivo de la colección
ia.package(fotos, "datos", title="...", creators=["..."], measures=medidas)  # paquete para Zenodo
```

`package()` escribe los datos, su diccionario, los análisis, un Data Package
de Frictionless, un RO-Crate y una ficha de datos (*datasheet*) con la
composición, la procedencia, los derechos y lo que falta.

## Validación

* Procesos: 99,4 % correctos frente a las técnicas catalogadas de 21.105
  fotografías de la National Gallery of Art.
* Autores en Wikidata: 100 % de enlaces correctos en 200 fotógrafos de la
  National Gallery of Art (91,5 % enlazados con fechas de vida).
* Duplicados: 84 % de copias alteradas encontradas con 6 falsos por millón de
  pares (`robust=True, verify=True`).
* Medidas: siguen sin excepción cambios controlados de nitidez, brillo,
  contraste, saturación y ruido.

Detalles en [Validación](validation.md).

## Cuadernos

Siete cuadernos que se abren en Colab, desde los primeros pasos hasta un
estudio completo; véase [Notebooks](notebooks.md).

## Línea de comandos

```bash
image-archive search met "daguerreotype" -o fotos.csv
image-archive features fotos.csv -o medidas.csv
image-archive report fotos.csv -o informe.html --features medidas.csv
image-archive package fotos.csv -o datos --title "Mi estudio" --creator "Nombre Apellido"
```

## Sin programar

`image-archive app` abre **image-archive studio** en el navegador, en español o
inglés: reunir fotografías (museos, IIIF, OAI-PMH, imágenes propias), verlas
como láminas con su cartela, analizar derechos, décadas y procesos, autores,
imágenes y textos, y exportar a Excel, un informe, un mapa interactivo, un
paquete de datos y el código Python de cada paso ([más](studio.md)).
