# Reference

## Tables

::: image_archive.table
    options:
      members: [schema, measures, new_table, conform, combine]

::: image_archive.normalise
    options:
      members: [parse_dates, classify_process, classify_rights, processes]

## Access

::: image_archive.iiif
    options:
      members: [read_iiif, parse_manifest, read_annotations, iiif_image_url, build_manifest]

::: image_archive.oai
    options:
      members: [harvest, parse_oai]

::: image_archive.apis
    options:
      members: [search]

::: image_archive.bulkfiles
    options:
      members: [bulk]

::: image_archive.webpages
    options:
      members: [web, recipes, page_metadata, wpp_parse_listing, wpp_parse_detail]

::: image_archive.linked
    options:
      members: [sparql]

::: image_archive.local
    options:
      members: [read_folder, embedded_metadata, fill_from_embedded, download]

::: image_archive.http
    options:
      members: [configure, use_transport, ArchiveError]

::: image_archive.catalogs
    options:
      members: [update_catalogs, catalog_info, reset_catalogs, read_catalog, data_dir, CATALOGS]

::: image_archive.plugins
    options:
      members: [Connector, register_source, connectors, get_connector]

::: image_archive.policy
    options:
      members: [site_policy]

## Images

::: image_archive.visual
    options:
      members: [features, qc, qc_focus, qc_exposure, qc_metadata, vis, vis_saliency, vis_balance, vis_clutter, vis_harmony, photo, photo_tone, photo_dof]

::: image_archive.dedup
    options:
      members: [duplicates]

::: image_archive.embeddings
    options:
      members: [embed, Embeddings, clip_encoder]

## Analysis and export

::: image_archive.analysis
    options:
      members: [composition, representation, openness, compare_features, analysis_table, decade, Analysis]

::: image_archive.files
    options:
      members: [export, read_table, dictionary]

::: image_archive.example

## Texts, places and reports

::: image_archive.texts

::: image_archive.places

::: image_archive.reports

::: image_archive.packages

::: image_archive.explorer

## Seeing collections

::: image_archive.plots
    options:
      members: [montage, image_plot, palette_strip, timeline, show_grid]

## Contests

::: image_archive.contests
    options:
      members: [CONTESTS, winners, winners_from_table, contest_summary, normalise_outlet, outlet_type]

## Reading images

::: image_archive.vision
    options:
      members: [ocr, describe, tag, detect_objects, date_model, DateModel, circulation]

## Coding and reliability

::: image_archive.coding
    options:
      members: [Variable, Codebook, codebook, coding_sheet, label_studio, read_codes, code_clip, code_model, default_model, asker_for, claude_asker, openai_asker, krippendorff_alpha, reliability, compare_coders]

## Sampling and statistics

::: image_archive.stats

## Writing

::: image_archive.manuscript
    options:
      members: [methods_text, bibliography, figure_style, save_figure, credit_line, Plate, plate, permissions, quarto_project]

## Large collections

::: image_archive.database

## Makers

::: image_archive.wikidata
    options:
      members: [link_makers, fill_makers, clean_name, awards, members]
