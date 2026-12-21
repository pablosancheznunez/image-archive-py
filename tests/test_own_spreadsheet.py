"""Reading someone's own catalogue of images, with the columns they name."""

import image_archive as ia
from image_archive.columns import guess_columns, read_spreadsheet
from image_archive.studio.roles import ROLES


def test_own_catalogue(tmp_path) -> None:
    path = tmp_path / "inventario.csv"
    path.write_text(
        "Inventario,Título,Autor,Fecha,Técnica,Derechos\n"
        "F-001,Calle de Alcalá,Christian Franzen,1905,Gelatina de plata,Dominio público\n"
        "F-002,Retrato,,ca. 1890,albúmina,\n",
        encoding="utf-8",
    )
    guessed = guess_columns(read_spreadsheet(path), ROLES)
    assert guessed["title"] == "Título" and guessed["photographer"] == "Autor"
    assert guessed["medium"] == "Técnica"
    assert guessed["source_id"] == "Inventario" and guessed["rights_text"] == "Derechos"
    table = ia.read_spreadsheet(path, {v: k for k, v in guessed.items() if v}, source="municipal")
    assert list(table["photo_id"]) == ["municipal:F-001", "municipal:F-002"]
    assert list(table["process"]) == ["gelatin_silver", "albumen"] and table.loc[0, "date_start"] == 1905
    assert table.loc[0, "reuse"] == "open"
