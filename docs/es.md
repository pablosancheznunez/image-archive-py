# Guía en español

archive-image reúne fotografías de museos, bibliotecas y archivos en una sola
tabla, deja claros sus derechos, mide las imágenes y describe las
colecciones. Es la versión en Python del paquete de R
[photoarchive](https://github.com/pablosancheznunez/photoarchive): las dos
comparten esquema y dan los mismos resultados.

## Instalación

```bash
pip install "archive-image @ git+https://github.com/pablosancheznunez/archive-image"
pip install "archive-image[notebook,people] @ git+https://github.com/pablosancheznunez/archive-image"  # con gráficos y caras
```

## Primeros pasos

```python
import archive_image as aimg

# Los archivos piden que quien descarga se identifique: un correo o una web.
aimg.configure(contact="https://tu-proyecto.example", cache="~/.cache/archive-image")

fotos = aimg.example()                  # 20 fotografías de dominio público, sin conexión
fotos[["title", "photographer", "date_text", "process", "reuse"]]
```

Cada fila es una fotografía, con 82 columnas comunes: título, autor, fechas
interpretadas (`date_start`, `date_end`), proceso fotográfico enlazado al
Getty AAT, lugar, derechos (`reuse`: `open`, `attribution`,
`non_commercial`, `restricted` o `unknown`) y de dónde y cuándo se obtuvo
(`request_url`, `retrieved_at`). `aimg.schema()` describe todas.

## Obtener fotografías

| Fuente | Cómo |
| --- | --- |
| The Met, Art Institute of Chicago, Cleveland, Getty, Europeana, Smithsonian, Wikimedia Commons | `aimg.search("met", "daguerrotipo")` |
| Colecciones completas de The Met, MoMA, Cleveland y la National Gallery of Art | `aimg.bulk("nga")` |
| Cualquier manifiesto o colección IIIF | `aimg.read_iiif(url)` |
| Cualquier repositorio OAI-PMH (bibliotecas digitales) | `aimg.harvest(url, set="fotografia")` |
| World Press Photo y webs con schema.org u Open Graph | `aimg.web("world_press_photo", years=[2025], contact=..., legal_basis=...)` |
| Premiados (World Press Photo, IPA, Pulitzer, Premio Nacional de Fotografía...) y agencias (Magnum, AP, AFP...) | `aimg.awards("premio_nacional_fotografia")`, `aimg.members("magnum")` |
| Una carpeta propia, con EXIF y un CSV de metadatos | `aimg.read_folder("carpeta")` |

Las fotografías de Magnum, Getty Images o IPA no se pueden descargar: no
tienen API pública y sus condiciones lo prohíben. Sí se obtienen sus
fotógrafos y premiados desde Wikidata, para buscarlos después en los museos.

## Derechos y uso responsable

Las imágenes que no son abiertas solo se analizan si se indica una base
legal, y solo en memoria:

```python
base = "Minería de textos y datos con fines de investigación científica (Directiva UE 2019/790, art. 3)"
medidas = aimg.features(fotos, legal_basis=base)
```

Las peticiones se identifican, esperan entre una y otra, y respetan
robots.txt y las reservas de minería de textos y datos (`aimg.site_policy(url)`).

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
aimg.composition(fotos).process_timeline                 # cuándo aparece cada proceso
aimg.representation(fotos, attribute="gender").by_group  # con intervalos de Wilson
aimg.openness(fotos).public_domain_gap                   # dominio público no marcado como abierto
aimg.compare_features(fotos, medidas, by="source", ci="bootstrap")
aimg.text(fotos, by="source", lang=["es", "en"])         # palabras frecuentes, características y temas
aimg.fill_places(fotos)                                  # país y continente
aimg.link_makers(fotos)                                  # autores enlazados a Wikidata, con puntuación
```

## Compartir los resultados

```python
aimg.report(fotos, "informe.html", features=medidas)     # informe completo en un solo archivo
aimg.explore(fotos, "mapa.html", measures=medidas)       # mapa interactivo de la colección
aimg.package(fotos, "datos", title="...", creators=["..."], measures=medidas)  # paquete para Zenodo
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
archive-image search met "daguerreotype" -o fotos.csv
archive-image features fotos.csv -o medidas.csv
archive-image report fotos.csv -o informe.html --features medidas.csv
archive-image package fotos.csv -o datos --title "Mi estudio" --creator "Nombre Apellido"
```
