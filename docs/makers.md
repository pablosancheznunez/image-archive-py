# Linking makers to Wikidata

Archives describe photographers unevenly: one records nationality and life
dates, another only a name, written as "Thomson, John" or "John Thomson
(Scottish, 1837-1921)". Linking names to Wikidata gives gender,
nationality, life dates and the Getty ULAN identifier in the same form for
every archive, which studies of representation need.

```python
links = aimg.link_makers(photos)          # one row per distinct name
links["status"].value_counts()            # linked / ambiguous / not found / anonymous
photos = aimg.fill_makers(photos, links)  # fills empty fields only
aimg.representation(photos, attribute="gender")
```

## How names are matched

1. Names are cleaned: inverted forms are put in order, life dates and
   qualifiers are taken out, and anonymous makers are set aside.
2. Each name is searched in Wikidata twice: among all items and among
   people recorded as photographers, so that common names do not hide the
   photographer among namesakes.
3. Candidates who are people are scored: 0.5 for the same name or alias
   (0.25 for a similar one), +0.3 if they are photographers (+0.15 for other
   artists), and, when the archive gives life dates (in the name, the
   biography or its own fields), +0.2 for each date that agrees and −0.5
   for each that does not.
4. A name is `linked` when the best candidate scores at least 0.7 and 0.15
   more than the next one; otherwise it is `ambiguous`.

The `reasons` column says why each link was proposed. Review the ambiguous
names and a sample of the linked ones; change `status` to accept or reject
links, keep the reviewed table with your data, and pass it to
`fill_makers()`. Values recorded by the archive are never overwritten.

!!! note "Limits"
    Wikidata is edited by volunteers. It covers well-known, Western and male
    photographers better than others, so the makers that cannot be linked
    are not a random sample. Report the share of makers and of images that
    were linked, by archive, next to any result on representation. Gender is
    reported as Wikidata records it.
