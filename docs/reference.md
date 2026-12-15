# Reference

## Tables

::: imagearchive.table
    options:
      members: [schema, measures, new_table, conform, combine]

::: imagearchive.normalise
    options:
      members: [parse_dates, classify_process, classify_rights, processes]

## Access

::: imagearchive.iiif
    options:
      members: [read_iiif, parse_manifest, read_annotations, iiif_image_url, build_manifest]

::: imagearchive.oai
    options:
      members: [harvest, parse_oai]

::: imagearchive.apis
    options:
      members: [search]

::: imagearchive.local
    options:
      members: [read_folder, embedded_metadata, fill_from_embedded, download]

::: imagearchive.http
    options:
      members: [configure, use_transport, ArchiveError]

::: imagearchive.policy
    options:
      members: [site_policy]

## Images

::: imagearchive.visual
    options:
      members: [features, qc, qc_focus, qc_exposure, qc_metadata, vis, vis_saliency, vis_balance, vis_clutter, vis_harmony, photo, photo_tone, photo_dof]

::: imagearchive.dedup
    options:
      members: [duplicates]

::: imagearchive.embeddings
    options:
      members: [embed, Embeddings, clip_encoder]

## Analysis and export

::: imagearchive.analysis
    options:
      members: [composition, representation, openness, compare_features, analysis_table, decade, Analysis]

::: imagearchive.files
    options:
      members: [export, read_table, dictionary]

::: imagearchive.example
