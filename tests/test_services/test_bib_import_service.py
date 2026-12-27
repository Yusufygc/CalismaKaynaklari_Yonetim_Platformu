from pathlib import Path

from services.bib_import_service import parse_bibliography_file, parse_bibtex, parse_ris


def test_parse_bibtex_handles_nested_braces_authors_and_turkish():
    raw = r"""
    @comment{ignored}
    @article{yilmaz2024derin,
      title = {{Derin Öğrenme} ve {Türkçe} Doğal Dil İşleme},
      author = {Yılmaz, Ahmet and Kaya, Zeynep},
      journal = {Yapay Zeka Dergisi},
      year = {2024},
      doi = {https://doi.org/10.1234/yzd.2024.01},
      keywords = {nlp, derin öğrenme; transformers},
      abstract = {Kısa bir özet metni.}
    }
    """
    entries = parse_bibtex(raw)

    assert len(entries) == 1
    entry = entries[0]
    assert entry.title == "Derin Öğrenme ve Türkçe Doğal Dil İşleme"
    assert entry.authors == ["Ahmet Yılmaz", "Zeynep Kaya"]
    assert entry.year == 2024
    assert entry.venue == "Yapay Zeka Dergisi"
    assert entry.doi == "10.1234/yzd.2024.01"
    assert entry.url == "https://doi.org/10.1234/yzd.2024.01"
    assert entry.tags == ["nlp", "derin öğrenme", "transformers"]


def test_parse_ris_blocks():
    raw = "\n".join([
        "TY  - JOUR",
        "TI  - Graph Neural Networks Survey",
        "AU  - Wu, Zonghan",
        "AU  - Pan, Shirui",
        "PY  - 2021/01/01",
        "JO  - IEEE TNNLS",
        "DO  - 10.1109/TNNLS.2020.2978386",
        "KW  - gnn",
        "KW  - survey",
        "ER  - ",
    ])
    entries = parse_ris(raw)

    assert len(entries) == 1
    entry = entries[0]
    assert entry.title == "Graph Neural Networks Survey"
    assert entry.authors == ["Zonghan Wu", "Shirui Pan"]
    assert entry.year == 2021
    assert entry.doi == "10.1109/tnnls.2020.2978386"
    assert entry.tags == ["gnn", "survey"]


def test_parse_bibliography_file_dispatches_by_extension(tmp_path: Path):
    bib = tmp_path / "refs.bib"
    bib.write_text('@article{a, title={Alpha}, year={2023}}', encoding="utf-8-sig")
    ris = tmp_path / "refs.ris"
    ris.write_text("TY  - JOUR\nTI  - Beta\nER  - ", encoding="utf-8")

    assert [e.title for e in parse_bibliography_file(bib)] == ["Alpha"]
    assert [e.title for e in parse_bibliography_file(ris)] == ["Beta"]
    assert parse_bibliography_file(tmp_path / "ignored.txt") == []
