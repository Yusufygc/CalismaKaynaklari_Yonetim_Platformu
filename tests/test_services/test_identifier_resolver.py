from services.identifier_resolver import IdentifierResolver
from services.paper_market_service import PaperResult


class _FakeMarket:
    def __init__(self, result=None):
        self._result = result
        self.calls = []

    def find_paper_strict(self, doi=None, title=None):
        self.calls.append((doi, title))
        return self._result


class _FakeOA:
    def __init__(self, url=None):
        self._url = url

    def find_pdf_url(self, doi=None, title=None):
        return self._url


_ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <title>Attention Is All You Need</title>
    <summary>We propose the Transformer.</summary>
    <published>2017-06-12T17:57:34Z</published>
    <author><name>Ashish Vaswani</name></author>
    <author><name>Noam Shazeer</name></author>
    <arxiv:doi>10.48550/arXiv.1706.03762</arxiv:doi>
  </entry>
</feed>"""


def test_resolve_doi_falls_back_to_crossref_and_enriches_oa_pdf():
    def fake_json(url, _params):
        if "crossref" in url:
            return {
                "message": {
                    "title": ["Crossref Paper"],
                    "author": [{"given": "Ada", "family": "Lovelace"}],
                    "container-title": ["Nature"],
                    "issued": {"date-parts": [[2024]]},
                    "is-referenced-by-count": 42,
                }
            }
        return None

    resolver = IdentifierResolver(
        market=_FakeMarket(None),
        open_access=_FakeOA("https://oa.example/paper.pdf"),
        get_json=fake_json,
    )
    paper = resolver.resolve("10.1038/test")

    assert paper is not None
    assert paper.title == "Crossref Paper"
    assert paper.authors == ["Ada Lovelace"]
    assert paper.year == 2024
    assert paper.venue == "Nature"
    assert paper.pdf_url == "https://oa.example/paper.pdf"
    assert paper.has_pdf is True


def test_resolve_arxiv_parses_atom_xml():
    resolver = IdentifierResolver(get_text=lambda _url, _params: _ARXIV_XML)
    paper = resolver.resolve("arXiv:1706.03762v7")

    assert paper is not None
    assert paper.title == "Attention Is All You Need"
    assert paper.authors == ["Ashish Vaswani", "Noam Shazeer"]
    assert paper.year == 2017
    assert paper.pdf_url == "https://arxiv.org/pdf/1706.03762.pdf"
    assert paper.doi == "10.48550/arXiv.1706.03762"


def test_resolve_isbn_via_openlibrary():
    data = {
        "ISBN:9780262033848": {
            "title": "Introduction to Algorithms",
            "authors": [{"name": "Thomas H. Cormen"}],
            "publishers": [{"name": "MIT Press"}],
            "publish_date": "2009",
        }
    }
    resolver = IdentifierResolver(get_json=lambda _url, _params: data)
    paper = resolver.resolve("978-0-262-03384-8")

    assert paper is not None
    assert paper.title == "Introduction to Algorithms"
    assert paper.authors == ["Thomas H. Cormen"]
    assert paper.year == 2009
    assert paper.venue == "MIT Press"


def test_resolve_pmid_via_pubmed_with_pmc_pdf():
    data = {
        "result": {
            "32511420": {
                "title": "Sample Biomedical Study.",
                "authors": [{"name": "Smith J"}],
                "pubdate": "2020 Jun",
                "fulljournalname": "BMC Medicine",
                "articleids": [
                    {"idtype": "doi", "value": "10.1186/test"},
                    {"idtype": "pmc", "value": "PMC7284488"},
                ],
            }
        }
    }
    resolver = IdentifierResolver(get_json=lambda _url, _params: data)
    paper = resolver.resolve("PMID:32511420")

    assert paper is not None
    assert paper.title == "Sample Biomedical Study"
    assert paper.doi == "10.1186/test"
    assert paper.pdf_url == "https://pmc.ncbi.nlm.nih.gov/articles/PMC7284488/pdf/"


def test_resolve_for_pdf_checks_title_conflict():
    conflicting = PaperResult(
        title="Completely Unrelated Chemistry Paper", authors=[], year=2020,
        citation_count=0, url="https://x.org/c", abstract=None,
    )
    resolver = IdentifierResolver(market=_FakeMarket(conflicting))

    assert resolver.resolve_for_pdf(title="Deep Learning Optimization Methods") is None
