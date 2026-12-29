---
hide: [navigation, toc]
---

<div class="home" markdown="0">
<h1>Study photographs from many archives as one collection</h1>
<ul class="wall">
<li><img src="assets/prints/aic-38930.jpg" width="168" height="205" alt="Pale silhouettes of two plants on pinkish brown paper"><p><a href="https://www.artic.edu/artworks/38930">Two Plant Specimens</a><br>William Henry Fox Talbot, 1839<br>Salted paper<br>Art Institute of Chicago<br><span class="right">Open, CC0</span></p></li>
<li><img src="assets/prints/aic-125577.jpg" width="210" height="120" alt="Two album pages of ferns, one brown on cream and one white on blue"><p><a href="https://www.artic.edu/artworks/125577">Fern study, from the Hatton Fern Album</a><br>Unknown maker, c. 1850<br>Cyanotype<br>Art Institute of Chicago<br><span class="right">Open, CC0</span></p></li>
<li><img src="assets/prints/aic-63554.jpg" width="210" height="160" alt="A river valley between dark conifers"><p><a href="https://www.artic.edu/artworks/63554">Big River, from the Rancherie, Mendocino, California</a><br>Carleton Watkins, 1863<br>Albumen<br>Art Institute of Chicago<br><span class="right">Open, CC0</span></p></li>
<li><img src="assets/prints/aic-66472.jpg" width="168" height="201" alt="Georgia O&#x27;Keeffe in profile, with raised hands"><p><a href="https://www.artic.edu/artworks/66472">Georgia O&#x27;Keeffe</a><br>Alfred Stieglitz, 1919/20<br>Platinum<br>Art Institute of Chicago<br><span class="right">Open, CC0</span></p></li>
<li><img src="assets/prints/cma-439503.jpg" width="225" height="116" alt="Three portraits of a woman in a fur stole, side by side"><p><a href="https://clevelandart.org/art/2021.67">Ernestine Nadar, the artist&#x27;s wife</a><br>Nadar, c. 1880–83<br>Gelatin silver<br>Cleveland Museum of Art<br><span class="right">Open, CC0</span></p></li>
<li><img src="assets/prints/cma-92759.jpg" width="158" height="225" alt="A huge round boulder on a slope, with people below it"><p><a href="https://clevelandart.org/art/2019.68">Krishna&#x27;s Butter Ball, Mahabalipuram</a><br>Unknown maker, c. 1900s<br>Printing out paper<br>Cleveland Museum of Art<br><span class="right">Open, CC0</span></p></li>
</ul>
<div class="opening">
<p class="lead">Each museum describes its photographs in its own way. image-archive puts them in one table, with the same dates, processes and rights for all, and measures what the images look like. It is for historians, curators and anyone who studies images in quantity.</p>
<p class="ways"><a class="main" href="studio/">Open the studio, without code</a> <a href="access/">Get images with Python</a></p>
</div>

<h2>What can you find out?</h2>
<ul class="asks">
<li><a href="analysis/">Who is in the collection, and who is missing?</a></li>
<li><a href="measures/">Did photographs become darker, sharper or more colourful?</a></li>
<li><a href="measures/">Is the same picture in two archives, cropped or mirrored?</a></li>
<li><a href="rights/">Which images can I publish, and on what terms?</a></li>
<li><a href="contests/">Which agencies win the photojournalism prizes?</a></li>
<li><a href="coding/">Do two people see the same thing in an image?</a></li>
</ul>
</div>

## Start

```bash
pip install image-archive
```

```python
import image_archive as ia

photos = ia.example()                        # twenty photographs, some of them above
ia.composition(photos).processes             # what the collection holds
study = ia.analysis_table(photos, ia.features(photos))
ia.montage(study, sort_by="date_start").save("montage.jpg")
```

With real archives, change the first line for `ia.search("aic", "street")`, a
[IIIF manifest, an OAI-PMH repository or your own folder](access.md).

Images that are not open are analysed only if you state the legal basis, and are never
stored: see [rights and responsible use](rights.md). How well dates, processes and duplicates
are recognised was measured against museum data: see [validation](validation.md).

It also works from the [command line](cli.md) and with [AI assistants](assistants.md).
Hay una [guía en español](es.md).

## Citation

Sánchez-Núñez, P. (2026). *image-archive: Images across digital archives: access, harmonisation,
rights and analysis* [Computer software]. Zenodo. <https://doi.org/10.5281/zenodo.25274619>

The photographs of this page are in the public domain (CC0), from the Art Institute of Chicago
and the Cleveland Museum of Art.
