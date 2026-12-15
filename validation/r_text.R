# Reference results of pa_text() for the parity test of aimg.text().
suppressMessages(library(photoarchive))
tx <- pa_text(pa_example(), by = "source")
write.csv(tx$terms, "tests/parity/r/text_terms.csv", row.names = FALSE)
write.csv(tx$keyness, "tests/parity/r/text_keyness.csv", row.names = FALSE)
write.csv(tx$themes_by_group, "tests/parity/r/text_themes.csv", row.names = FALSE)
cat(nrow(tx$terms), nrow(tx$keyness), "\n")
