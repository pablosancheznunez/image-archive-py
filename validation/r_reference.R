# Reference measures computed with the R package photoarchive, to check that
# image-archives (Python) gives the same results on the same images.
#
# Usage: Rscript validation/r_reference.R <folder of images> <output folder>
# Needs photoarchive >= 0.2.0.

args <- commandArgs(trailingOnly = TRUE)
images <- normalizePath(args[1], winslash = "/")
out <- args[2]
dir.create(out, showWarnings = FALSE, recursive = TRUE)
suppressPackageStartupMessages(library(photoarchive))

files <- sort(list.files(images, pattern = "\\.(jpe?g|png)$", full.names = TRUE, ignore.case = TRUE))
ids <- basename(files)
fix_ids <- function(d) { d$photo_id <- basename(d$photo_id); d$file <- NULL; d }

write <- function(d, name) utils::write.csv(d, file.path(out, paste0(name, ".csv")), row.names = FALSE, na = "")

write(fix_ids(pa_features(files)), "features")
write(fix_ids(pa_qc(files)), "qc")
write(fix_ids(pa_vis(files)), "vis")
write(fix_ids(pa_photo(files)), "photo")

hex <- function(bits) {
  v <- as.integer(bits)
  paste(vapply(split(v, rep(1:16, each = 4)), function(b) sprintf("%x", sum(b * c(8, 4, 2, 1))), ""), collapse = "")
}
hashes <- do.call(rbind, lapply(files, function(f) {
  h <- photoarchive:::dhash_all(f)
  data.frame(photo_id = basename(f), transform = names(h), hash = vapply(h, hex, ""), stringsAsFactors = FALSE)
}))
write(hashes, "dhash")
d <- pa_duplicates(files)
d$photo_id_a <- basename(d$photo_id_a)
d$photo_id_b <- basename(d$photo_id_b)
write(d, "duplicates")

dates <- c("1936", "ca. 1936", "c.1936", "1930s", "1876-77", "1919/20", "July 28, 1845", "before 1900",
           "after 1945", "19th century", "early 20th century", "mid 19th century", "late 19th century",
           "s. XIX", "siglo XX", "XIXe siècle", "1850-1860", "n.d.", "1936?", "hacia 1920", "", NA)
write(pa_parse_dates(dates), "dates")
media <- c("Albumen silver print from glass negative", "gelatina de plata", "Chromogenic print", "oil on canvas",
           "Daguerreotype", "Cianotipo", "platinum print", "Gum bichromate print", "inkjet print", "Autochrome",
           "Photogravure", "papel salado", "dye transfer print", "Polaroid", NA)
write(cbind(text = media, pa_classify_process(media)), "processes")
rights <- c("http://creativecommons.org/publicdomain/zero/1.0/", "http://rightsstatements.org/vocab/InC/1.0/",
            "CC BY-SA 4.0", "(c) The photographer", "Public domain", "https://creativecommons.org/licenses/by-nc/4.0/",
            "http://rightsstatements.org/vocab/NoC-US/1.0/", "No known copyright restrictions", NA)
write(cbind(text = rights, pa_classify_rights(rights)), "rights")
cat("Reference written to", out, "\n")
