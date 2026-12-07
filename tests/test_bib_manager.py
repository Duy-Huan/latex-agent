"""TDD tests for leafgit.bib_manager (BibTeX parser, normalizer, Google Scholar Cite->BibTeX)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from leafgit.bib_manager import (
    BibManager,
    ScholarBibClient,
    ScholarRateLimitError,
    parse_bibtex,
    serialize_bibtex,
)

SAMPLE_BIB = """@article{smith2025,
  title = {Local-First {LaTeX} Workflows},
  author = {Smith, Jane and Doe, John},
  journal = {Journal of Systems},
  year = {2025},
  url = {https://example.org/paper}
}

@inproceedings{huan2026leafgit,
  title="LeafGit: Syncing GitHub and Overleaf",
  author="Duy-Huan",
  booktitle="ICML",
  year="2026"
}
"""


def test_parse_and_serialize_bibtex_roundtrip() -> None:
    entries = parse_bibtex(SAMPLE_BIB)
    assert len(entries) == 2
    assert entries[0].cite_key == "smith2025"
    assert entries[0].entry_type == "article"
    assert entries[0].title == "Local-First {LaTeX} Workflows"
    assert entries[0].venue == "Journal of Systems"
    assert entries[0].url == "https://example.org/paper"
    assert "scholar.google.com" in entries[0].scholar_url

    assert entries[1].cite_key == "huan2026leafgit"
    assert entries[1].venue == "ICML"

    serialized = serialize_bibtex(entries)
    reparsed = parse_bibtex(serialized)
    assert [e.cite_key for e in reparsed] == ["smith2025", "huan2026leafgit"]

    # Bare numeric field + trailing incomplete field + dangling equals
    edge = parse_bibtex("@misc{bare2024, year = 2024, brokenfield}\n@misc{eq2024, a =}")
    assert edge[0].year == "2024"
    assert edge[1].cite_key == "eq2024"


def test_scholar_polite_sleep_invokes_random_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    import time

    slept: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda s: slept.append(s))
    client = ScholarBibClient(delay_range=(2.0, 4.0))
    client._polite_sleep()
    assert len(slept) == 1
    assert 2.0 <= slept[0] <= 4.0


def test_scholar_client_fetches_cite_bibtex_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    search_html = (
        '<div class="gs_r gs_or gs_scl" data-cid="AbCd1234EfGh">'
        '<h3 class="gs_rt">'
        '<a href="https://arxiv.org/abs/2501.00001">Attention Is All You Need</a>'
        "</h3></div>"
    )
    cite_html = (
        '<a class="gs_citi" href="https://scholar.googleusercontent.com/scholar.bib?q=info:AbCd1234EfGh">'
        "BibTeX</a>"
    )
    bib_text = (
        "@inproceedings{vaswani2017attention,\n"
        "  title={Attention is all you need},\n"
        "  author={Vaswani, Ashish and others},\n"
        "  booktitle={NeurIPS},\n"
        "  year={2017}\n"
        "}\n"
    )

    responses = [
        httpx.Response(200, text=search_html),
        httpx.Response(200, text=cite_html),
        httpx.Response(200, text=bib_text),
    ]
    call_idx = {"i": 0}

    def fake_get(self: httpx.Client, url: str, **kwargs: object) -> httpx.Response:
        resp = responses[call_idx["i"]]
        call_idx["i"] += 1
        return resp

    monkeypatch.setattr(httpx.Client, "get", fake_get)

    client = ScholarBibClient(delay_range=(0.0, 0.0))
    res = client.search_and_fetch_bibtex("Attention is all you need")
    assert res is not None
    assert "vaswani2017attention" in res.bibtex
    assert res.paper_url == "https://arxiv.org/abs/2501.00001"
    assert "scholar.google.com" in res.scholar_url


def test_scholar_client_rate_limit_and_no_results(monkeypatch: pytest.MonkeyPatch) -> None:
    # HTTP 429 raises ScholarRateLimitError
    monkeypatch.setattr(
        httpx.Client,
        "get",
        MagicMock(return_value=httpx.Response(429, text="Too Many Requests")),
    )
    client = ScholarBibClient(delay_range=(0.0, 0.0), proxy="http://127.0.0.1:8080")
    with pytest.raises(ScholarRateLimitError):
        client.search_and_fetch_bibtex("test")

    # CAPTCHA page raises ScholarRateLimitError
    monkeypatch.setattr(
        httpx.Client,
        "get",
        MagicMock(
            return_value=httpx.Response(200, text="Please show you're not a robot / captcha")
        ),
    )
    with pytest.raises(ScholarRateLimitError):
        client.search_and_fetch_bibtex("test")

    # No data-cid match returns None
    monkeypatch.setattr(
        httpx.Client,
        "get",
        MagicMock(return_value=httpx.Response(200, text="<html>No results</html>")),
    )
    assert client.search_and_fetch_bibtex("nonexistent paper") is None

    # data-cid found but no BibTeX link in cite dialog returns None
    resps = [
        httpx.Response(200, text='<div data-cid="XYZ999"></div>'),
        httpx.Response(200, text="<div>No bib link</div>"),
    ]
    it = iter(resps)
    monkeypatch.setattr(httpx.Client, "get", lambda self, url, **kw: next(it))
    assert client.search_and_fetch_bibtex("missing bib link") is None


def test_bib_manager_crud_and_scholar_normalize(tmp_path: Path) -> None:
    bib_file = tmp_path / "refs.bib"
    bib_file.write_text(SAMPLE_BIB, encoding="utf-8")

    fake_scholar = MagicMock(spec=ScholarBibClient)
    from leafgit.bib_manager import ScholarResult

    fake_scholar.search_and_fetch_bibtex.return_value = ScholarResult(
        title="Local-First LaTeX Workflows",
        bibtex=(
            "@article{smith2025local,\n"
            "  title={Local-First LaTeX Workflows},\n"
            "  author={Smith, Jane and Doe, John},\n"
            "  journal={ACM Transactions on Systems},\n"
            "  year={2025}\n"
            "}"
        ),
        scholar_url="https://scholar.google.com/scholar?q=Local-First+LaTeX+Workflows",
        paper_url="https://dl.acm.org/doi/10.1145/12345",
    )

    mgr = BibManager(scholar_client=fake_scholar)
    entries = mgr.list_entries(bib_file)
    assert len(entries) == 2

    # Normalize single entry with Google Scholar — MUST preserve original cite_key `smith2025`!
    report = mgr.normalize_file(bib_file, sync_scholar=True, cite_key="smith2025")
    assert report["updated"] == ["smith2025"]
    updated_entries = {e.cite_key: e for e in mgr.list_entries(bib_file)}
    assert "smith2025" in updated_entries
    assert updated_entries["smith2025"].venue == "ACM Transactions on Systems"

    # Normalize formatting only (no Scholar)
    report_local = mgr.normalize_file(bib_file, sync_scholar=False)
    assert report_local["total"] == 2

    # Add new entry & duplicate update
    added = mgr.add_entry(
        bib_file,
        "@misc{new2026,\n  title={New Preprint},\n  author={Alice},\n  year={2026}\n}",
    )
    assert added.cite_key == "new2026"
    assert len(mgr.list_entries(bib_file)) == 3

    # Delete entry
    assert mgr.delete_entry(bib_file, "new2026") is True
    assert mgr.delete_entry(bib_file, "nonexistent") is False

    # Missing file returns empty list
    assert mgr.list_entries(tmp_path / "missing.bib") == []

    # Invalid BibTeX raises ValueError
    with pytest.raises(ValueError, match="No valid BibTeX"):
        mgr.add_entry(bib_file, "not valid bibtex")


def test_semantic_scholar_crossref_paper_reader_and_verify_citations(
    sample_git_repo: Path, config_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypdf import PdfWriter

    from leafgit.bib_manager import (
        CrossrefClient,
        PaperReader,
        SemanticScholarClient,
        verify_citations,
    )

    # Create a tiny valid PDF in memory for pypdf extraction test
    pdf_path = config_dir / "sample_paper.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with pdf_path.open("wb") as fp:
        writer.write(fp)
    pdf_bytes = pdf_path.read_bytes()

    # Mock Semantic Scholar Graph API response
    s2_payload = {
        "data": [
            {
                "paperId": "s2_12345",
                "title": "Local First LaTeX",
                "year": 2025,
                "venue": "ICML",
                "citationCount": 42,
                "abstract": "We present a local-first LaTeX synchronization framework.",
                "tldr": {"text": "A local-first LaTeX sync tool."},
                "openAccessPdf": {"url": "https://arxiv.org/pdf/2501.00001.pdf"},
                "externalIds": {"DOI": "10.1145/99999", "ArXiv": "2501.00001"},
                "authors": [{"name": "Jane Smith"}],
                "citationStyles": {"bibtex": "@article{smith2025, title={Local First LaTeX}}"},
            }
        ]
    }

    def fake_get(self: httpx.Client, url: str, **kwargs: object) -> httpx.Response:
        if "semanticscholar.org" in url:
            return httpx.Response(200, json=s2_payload)
        if "crossref.org" in url:
            return httpx.Response(200, text="@article{doi2025, title={DOI Paper}, year={2025}}")
        if "arxiv.org/pdf" in url:
            return httpx.Response(200, content=pdf_bytes)
        return httpx.Response(404, text="not found")

    monkeypatch.setattr(httpx.Client, "get", fake_get)

    s2 = SemanticScholarClient(api_key="test-key")
    paper_meta = s2.search_paper("Local First LaTeX")
    assert paper_meta is not None
    assert paper_meta.citation_count == 42
    assert paper_meta.tldr == "A local-first LaTeX sync tool."
    assert paper_meta.arxiv_id == "2501.00001"

    cr = CrossrefClient()
    doi_bib = cr.fetch_bibtex_by_doi("10.1145/99999")
    assert doi_bib is not None and "doi2025" in doi_bib

    # Enrich & read cited paper via PaperReader
    reader = PaperReader(repo_path=sample_git_repo, cache_dir=config_dir / "paper_cache")
    enriched = reader.enrich_bib(sample_git_repo / "refs.bib")
    assert enriched["enriched"] == ["smith2025"]
    assert (sample_git_repo / ".paper_materials" / "bib_knowledge.json").exists()

    read_out = reader.read_paper("smith2025", sample_git_repo / "refs.bib")
    assert read_out["cite_key"] == "smith2025"
    assert "local-first LaTeX" in read_out["abstract"]
    assert read_out["citation_count"] == 42
    assert read_out["pdf_cached"] is True

    # Verify citations across .tex files (including ignored .paper_materials/*.tex)
    ignored_dir = sample_git_repo / ".paper_materials" / "03_latex_template"
    ignored_dir.mkdir(parents=True, exist_ok=True)
    (ignored_dir / "template.tex").write_text("\\cite{ignored_tpl}\n", encoding="utf-8")
    (sample_git_repo / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\n"
        "See \\cite{smith2025} and \\citep{hallucinated2099}.\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    ver = verify_citations(sample_git_repo, sample_git_repo / "refs.bib")
    assert ver["valid_keys"] == ["smith2025"]
    assert ver["missing_in_bib"] == ["hallucinated2099"]
    assert ver["all_valid"] is False

    # Edge cases: non-200, empty data, corrupt knowledge, arxiv_id fallback
    monkeypatch.setattr(
        httpx.Client, "get", MagicMock(return_value=httpx.Response(500, text="err"))
    )
    assert s2.search_paper("fail") is None
    assert cr.fetch_bibtex_by_doi("10.0000/bad") is None

    monkeypatch.setattr(
        httpx.Client, "get", MagicMock(return_value=httpx.Response(200, json={"data": []}))
    )
    assert s2.search_paper("empty") is None

    reader.knowledge_path.write_text("bad-json", encoding="utf-8")
    assert reader.load_knowledge() == {}
    assert reader.enrich_bib(sample_git_repo / "refs.bib", cite_key="other_key")["enriched"] == []

    # read_paper auto-enriches & falls back to arxiv_id PDF URL when open_access_pdf is empty
    reader.save_knowledge({"arxivonly": {"title": "ArXiv Paper", "arxiv_id": "2501.99999"}})
    monkeypatch.setattr(httpx.Client, "get", MagicMock(return_value=httpx.Response(404, text="no")))
    out_ax = reader.read_paper("arxivonly", sample_git_repo / "refs.bib")
    assert out_ax["pdf_url"] == "https://arxiv.org/pdf/2501.99999.pdf"
    assert (
        reader.read_paper("unknown_key", sample_git_repo / "refs.bib")["cite_key"] == "unknown_key"
    )
