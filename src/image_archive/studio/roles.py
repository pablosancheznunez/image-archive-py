"""The columns image-archive studio asks for when someone brings their own catalogue of images."""

from __future__ import annotations

from ..columns import Role

__all__ = ["ROLES"]

ROLES: list[Role] = [
    Role("title", ("título", "titulo", "nombre", "name", "object title", "caption"), "text", True,
         ("Título o descripción breve de la imagen.", "Title or short description of the image.")),
    Role("source_id", ("inventario", "número de inventario", "signatura", "id", "identificador", "inventory", "accession number", "object number"), "text", False,
         ("Número de inventario o signatura.", "Inventory or accession number.")),
    Role("photographer", ("autor", "autora", "fotógrafo", "fotógrafa", "fotografo", "creador", "author", "maker", "artist", "creator"), "text", False,
         ("Autor, estudio o agencia; vacío si se desconoce.", "Maker, studio or agency; empty if unknown.")),
    Role("date_text", ("fecha", "año", "date", "year", "datación", "dating"), "date", False,
         ("Fecha como la tengas: 1905, ca. 1890, 1920-1930…", "Date as you have it: 1905, ca. 1890, 1920-1930…")),
    Role("medium", ("técnica", "tecnica", "procedimiento", "proceso", "soporte", "medium", "technique", "process"), "text", False,
         ("Técnica o proceso (gelatina de plata, albúmina…).", "Technique or process (gelatin silver, albumen…).")),
    Role("place_text", ("lugar", "localización", "place", "location", "ciudad", "city"), "text", False,
         ("Lugar representado o de toma.", "Place shown or where it was taken.")),
    Role("description", ("descripción", "descripcion", "description", "notas", "notes", "observaciones"), "text", False,
         ("Descripción.", "Description.")),
    Role("subjects", ("materias", "temas", "palabras clave", "keywords", "subjects", "tags"), "list", False,
         ("Materias o palabras clave, separadas por punto y coma.", "Subjects or keywords, separated by semicolons.")),
    Role("rights_text", ("derechos", "licencia", "rights", "license", "licence", "copyright"), "text", False,
         ("Derechos o licencia.", "Rights or licence.")),
    Role("credit_line", ("crédito", "credito", "línea de crédito", "credit", "credit line", "procedencia"), "text", False,
         ("Línea de crédito que pide la institución.", "Credit line the institution asks for.")),
    Role("url", ("enlace", "página", "link", "page", "web"), "url", False,
         ("Página de la imagen.", "Page of the image.")),
    Role("image_url", ("imagen", "archivo de imagen", "image", "image url", "file url", "iiif"), "url", False,
         ("Dirección del archivo de imagen.", "Address of the image file.")),
]  # fmt: skip
