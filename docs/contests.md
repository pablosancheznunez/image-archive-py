# Photojournalism contests

Contests decide which photographs of the news are remembered. image-archives
reads their lists of winners into one table, so that the questions of a study
can be asked of all of them at once: who wins, for which outlets, whether a
few agencies dominate, and whether that has changed.

## The winners

```python
import pandas as pd
import image_archives as ia

ia.CONTESTS                                            # the contests that can be named
feature = ia.winners("pulitzer_feature_photography")   # 1968 onwards
breaking = ia.winners("pulitzer_breaking_news_photography")  # with Spot News, 1968-1999
early = ia.winners("pulitzer_photography")             # 1942-1967
poy = ia.winners("pictures_of_the_year", years=range(2020, 2024))
basis = "Text and data mining for scientific research (EU Directive 2019/790, art. 3)"
wpp = ia.winners("world_press_photo", years=range(1955, 2026), contact="you@example.org", legal_basis=basis)
```

Every table has the same columns: `contest`, `year`, `category`, `prize`,
`photographer`, `outlet`, `outlet_type` (agency, collective, magazine,
newspaper, independent or other), `title`, `citation`, `staff` (an award to a
newspaper's staff), `url`, `source_url` and `retrieved_at`. Outlets are
standardised (`AP` becomes `Associated Press`; freelancers are
`Independent`) with `normalise_outlet()` and classified with
`outlet_type()`. Any table of winners kept by hand can be brought to the
same columns with `winners_from_table()`.

| Contest | Source | Years |
| --- | --- | --- |
| Pulitzer Prizes for photography | Wikipedia's lists, which cite the Pulitzer board | 1942 onwards |
| Pictures of the Year International | poy.org's winners lists | 2020-2023 (the years it publishes) |
| World Press Photo | The contest's own site and its archive, read with `web()` | 1955 onwards |
| IPA, Hasselblad, national prizes | Wikidata, with `awards()` | uneven coverage |

## Who wins

```python
awards = pd.concat([feature, breaking, early], ignore_index=True)
ia.contest_summary(awards, by="decade")
```

For each contest and period, `contest_summary()` gives the number of awards
and outlets, the concentration among outlets (Herfindahl-Hirschman index,
0 to 10,000), the share of the leading outlet and the leading outlets, the
share of agencies and of staff awards, and the share of photographers who won
more than once.

## Has it changed

```python
yearly = awards.assign(agency=awards["outlet_type"].eq("agency")).groupby("year")["agency"].mean()
ia.mann_kendall(yearly)                        # monotonic trend and Sen's slope
ia.change_points(yearly, max_points=2)          # periods, chosen by BIC
ia.cramers_v(awards["contest"], awards["outlet_type"])
```

See [Sampling and statistics](statistics.md).

## The photographs

The images of contest winners are in copyright. The World Press Photo
winners can be analysed with a legal basis, in memory (`features()`,
`describe()`, `code_model()`); for the other contests, the photographs are
usually in the outlets' archives or in museum collections, which `search()`
can query by photographer. Agency photographs can be searched in Getty Images
editorial through its official API, with a customer key:
`ia.search("getty_images", "Pulitzer", key=...)` (metadata only).

The notebook [A study of photojournalism contests](notebooks.md) goes from
the lists of winners to a coded sample, its reliability and the methods
section of an article.

## Sources and limits

Wikipedia's lists are a secondary source: check doubtful rows against the
Pulitzer board's site and report the date of retrieval (`retrieved_at`). The
Pulitzer site, the Getty Images site and Magnum Photos do not allow automated
reading and are not read; Getty Images is reached only through its API.
