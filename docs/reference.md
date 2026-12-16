# Reference

## Tables

::: image_archives.table
    options:
      members: [schema, measures, new_table, conform, combine]

::: image_archives.normalise
    options:
      members: [parse_dates, classify_process, classify_rights, processes]

## Access

::: image_archives.iiif
    options:
      members: [read_iiif, parse_manifest, read_annotations, iiif_image_url, build_manifest]

::: image_archives.oai
    options:
      members: [harvest, parse_oai]

::: image_archives.apis
    options:
      members: [search]

::: image_archives.bulkfiles
    options:
      members: [bulk]

::: image_archives.webpages
    options:
      members: [web, recipes, page_metadata, wpp_parse_listing, wpp_parse_detail]

::: image_archives.linked
    options:
      members: [sparql]

::: image_archives.local
    options:
      members: [read_folder, embedded_metadata, fill_from_embedded, download]

::: image_archives.http
    options:
      members: [configure, use_transport, ArchiveError]

::: image_archives.plugins
    options:
      members: [Connector, register_source, connectors, get_connector]

::: image_archives.policy
    options:
      members: [site_policy]

## Images

::: image_archives.visual
    options:
      members: [features, qc, qc_focus, qc_exposure, qc_metadata, vis, vis_saliency, vis_balance, vis_clutter, vis_harmony, photo, photo_tone, photo_dof]

::: image_archives.dedup
    options:
      members: [duplicates]

::: image_archives.embeddings
    options:
      members: [embed, Embeddings, clip_encoder]

## Analysis and export

::: image_archives.analysis
    options:
      members: [composition, representation, openness, compare_features, analysis_table, decade, Analysis]

::: image_archives.files
    options:
      members: [export, read_table, dictionary]

::: image_archives.example

## Texts, places and reports

::: image_archives.texts

::: image_archives.places

::: image_archives.reports

::: image_archives.packages

::: image_archives.explorer

## Seeing collections

::: image_archives.plots
    options:
      members: [montage, image_plot, palette_strip, timeline, show_grid]

## Makers

::: image_archives.wikidata
    options:
      members: [link_makers, fill_makers, clean_name, awards, members]
