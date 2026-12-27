from pathlib import Path

import pytest

from pdfkit.api import extract_arxiv_id, extract_doi, extract_isbn, extract_pmid, parse_identifier
from pdfkit.domain.errors import DownloadError
from pdfkit.infra.downloader import download_to_temp
from pdfkit.infra.inspector import inspect_pdf
from tests.pdf_factory import write_multipage_text_pdf


class FakeResponse:
    def __init__(self, chunks, headers=None):
        self._chunks = chunks
        self.headers = headers or {}

    def iter_content(self, chunk_size=65536):
        yield from self._chunks

    def close(self):
        pass


class TestIdentifiers:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("10.1038/s41586-020-2649-2", ("doi", "10.1038/s41586-020-2649-2")),
            ("https://doi.org/10.1000/XYZ.1.", ("doi", "10.1000/xyz.1")),
            ("arXiv:2301.12345v2", ("arxiv", "2301.12345")),
            ("https://arxiv.org/pdf/2301.12345.pdf", ("arxiv", "2301.12345")),
            ("arXiv:hep-th/9901001v1", ("arxiv", "hep-th/9901001")),
            ("2301.00001", ("arxiv", "2301.00001")),
            ("PMID: 32511420", ("pmid", "32511420")),
            ("https://pubmed.ncbi.nlm.nih.gov/32511420/", ("pmid", "32511420")),
            ("978-0-262-03384-8", ("isbn", "9780262033848")),
            ("ISBN: 0-262-03384-4", ("isbn", "0262033844")),
            ("https://example.com/makale", None),
            ("sadece metin", None),
            ("", None),
        ],
    )
    def test_parse_identifier(self, raw, expected):
        assert parse_identifier(raw) == expected

    def test_checksum_rejects_invalid_isbn(self):
        assert extract_isbn("978-0-262-03384-9") is None
        assert extract_isbn("0-262-03384-0") is None
        assert extract_isbn("tel: 0532 123 45 67") is None

    def test_extractors(self):
        assert extract_doi("See 10.1145/1234567.1234568, thanks.") == "10.1145/1234567.1234568"
        assert extract_arxiv_id("Preprint https://arxiv.org/abs/1706.03762v7") == "1706.03762"
        assert extract_pmid("Cited as PMID: 12345678 in text") == "12345678"


class TestDownloaderMagicWindow:
    def test_accepts_pdf_with_bom_prefix_and_tiny_first_chunks(self, tmp_path: Path):
        chunks = [b"\xef\xbb\xbf", b"  %P", b"DF-1.7\n", b"body bytes"]
        path = download_to_temp(
            "https://example.org/a.pdf",
            fetch=lambda _url: FakeResponse(chunks),
            temp_dir=tmp_path,
            max_bytes=1024 * 1024,
        )
        assert path.read_bytes() == b"\xef\xbb\xbf  %PDF-1.7\nbody bytes"

    def test_rejects_html_exceeding_magic_window(self, tmp_path: Path):
        chunks = [b"<html>" + b"a" * 2000]
        with pytest.raises(DownloadError):
            download_to_temp(
                "https://example.org/not.pdf",
                fetch=lambda _url: FakeResponse(chunks),
                temp_dir=tmp_path,
                max_bytes=1024 * 1024,
            )


class TestInspectorRichIds:
    def test_finds_doi_arxiv_and_isbn_on_later_or_last_page(self, tmp_path: Path):
        pdf = tmp_path / "rich.pdf"
        pages = [
            ["Page 1 intro text with enough words to count as text layer " * 3],
            ["Page 2 background text"],
            ["Page 3 methods text"],
            ["Page 4 results text"],
            ["Page 5 has ISBN 978-0-262-03384-8 and arXiv:2301.12345v2"],
            ["Page 6 appendix"],
            ["Page 7 final page with doi 10.1038/s41586-020-2649-2"],
        ]
        write_multipage_text_pdf(pdf, pages)

        info = inspect_pdf(pdf)

        assert info.has_text_layer is True
        assert info.isbn == "9780262033848"
        assert info.arxiv_id == "2301.12345"
        assert info.doi == "10.1038/s41586-020-2649-2"
