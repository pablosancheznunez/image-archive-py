# Reference

## Tables

::: archive_image.table
    options:
      members: [schema, measures, new_table, conform, combine]

::: archive_image.normalise
    options:
      members: [parse_dates, classify_process, classify_rights, processes]

## Access

::: archive_image.iiif
    options:
      members: [read_iiif, parse_manifest, read_annotations, iiif_image_url, build_manifest]

::: archive_image.oai
    options:
      members: [harvest, parse_oai]

::: archive_image.apis
    options:
      members: [search]

::: archive_image.bulkfiles
    options:
      members: [bulk]

::: archive_image.webpages
    options:
      members: [web, recipes, page_metadata, wpp_parse_listing, wpp_parse_detail]

::: archive_image.linked
    options:
      members: [sparql]

::: archive_image.local
    options:
      members: [read_folder, embedded_metadata, fill_from_embedded, download]

::: archive_image.http
    options:
      members: [configure, use_transport, ArchiveError]

::: archive_image.plugins
    options:
      members: [Connector, register_source, connectors, get_connector]

::: archive_image.policy
    options:
      members: [site_policy]

## Images

::: archive_image.visual
    options:
      members: [features, qc, qc_focus, qc_exposure, qc_metadata, vis, vis_saliency, vis_balance, vis_clutter, vis_harmony, photo, photo_tone, photo_dof]

::: archive_image.dedup
    options:
      members: [duplicates]

::: archive_image.embeddings
    options:
      members: [embed, Embeddings, clip_encoder]

## Analysis and export

::: archive_image.analysis
    options:
      members: [composition, representation, openness, compare_features, analysis_table, decade, Analysis]

::: archive_image.files
    options:
      members: [export, read_table, dictionary]

::: archive_image.example

## Texts, places and reports

::: archive_image.texts

::: archive_image.places

::: archive_image.reports

::: archive_image.packages

::: archive_image.explorer

## Seeing collections

::: archive_image.plots
    options:
      members: [montage, image_plot, palette_strip, timeline, show_grid]

## Makers

::: archive_image.wikidata
    options:
      members: [link_makers, fill_makers, clean_name, awards, members]
