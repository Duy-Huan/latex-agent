"""BibTeX parser, normalizer, and Google Scholar (Cite -> BibTeX) client."""

from __future__ import annotations

import html
import os
import random
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

USER_AGENTS = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0",
    "Mozilla/5.0 (X11; Fedora; Linux x86_64; rv:131.0) Gecko/20100101 Firefox/131.0",
)

_ENTRY_START_RE = re.compile(r"@([a-zA-Z]+)\s*\{\s*([^,\s]+)\s*,")
_CID_RE = re.compile(r'data-cid="([^"]+)"')
_PAPER_LINK_RE = re.compile(r'<h3[^>]*class="gs_rt"[^>]*>.*?<a[^>]*href="([^"]+)"', re.DOTALL)
_BIB_LINK_RE = re.compile(r'href="(https://scholar\.googleusercontent\.com/scholar\.bib[^"]+)"')


class ScholarError(Exception):
    """Base error for Google Scholar requests."""


class ScholarRateLimitError(ScholarError):
    """Raised when Google Scholar rate-limits (HTTP 429) or requires CAPTCHA verification."""


class ScholarResult(BaseModel):
    """Official BibTeX and metadata fetched from Google Scholar Cite -> BibTeX."""

    title: str = ""
    bibtex: str
    scholar_url: str
    paper_url: str = ""


class BibEntry(BaseModel):
    """Structured representation of a single BibTeX entry."""

    cite_key: str
    entry_type: str = "article"
    title: str = ""
    author: str = ""
    year: str = ""
    venue: str = ""
    url: str = ""
    doi: str = ""
    scholar_url: str = ""
    fields: dict[str, str] = Field(default_factory=dict)
    raw_bibtex: str = ""


def _scholar_search_url(query: str) -> str:
    return f"https://scholar.google.com/scholar?q={urllib.parse.quote_plus(query)}"


def _parse_fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    i = 0
    n = len(body)
    while i < n:
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i >= n:
            break
        key_start = i
        while i < n and (body[i].isalnum() or body[i] in "_-"):
            i += 1
        key = body[key_start:i].strip().lower()
        while i < n and body[i] in " \t\r\n":
            i += 1
        if not key or i >= n or body[i] != "=":
            break
        i += 1
        while i < n and body[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        if body[i] == "{":
            depth = 1
            i += 1
            val_start = i
            while i < n and depth > 0:
                if body[i] == "{":
                    depth += 1
                elif body[i] == "}":
                    depth -= 1
                i += 1
            value = body[val_start : i - 1].strip()
        elif body[i] == '"':
            i += 1
            val_start = i
            while i < n and body[i] != '"':
                i += 1
            value = body[val_start:i].strip()
            i += 1
        else:
            val_start = i
            while i < n and body[i] not in ",\r\n}":
                i += 1
            value = body[val_start:i].strip()
        fields[key] = re.sub(r"\s+", " ", value)
    return fields


def format_bibtex_entry(entry: BibEntry) -> str:
    """Format a BibEntry into clean, normalized BibTeX with 2-space indentation."""
    ordered_keys = ["title", "author", "journal", "booktitle", "year", "volume", "number", "pages"]
    seen: set[str] = set()
    lines = [f"@{entry.entry_type}{{{entry.cite_key},"]
    for key in ordered_keys:
        if key in entry.fields and entry.fields[key]:
            lines.append(f"  {key} = {{{entry.fields[key]}}},")
            seen.add(key)
    for key in sorted(entry.fields.keys()):
        if key not in seen and entry.fields[key]:
            lines.append(f"  {key} = {{{entry.fields[key]}}},")
    if len(lines) > 1 and lines[-1].endswith(","):
        lines[-1] = lines[-1][:-1]
    lines.append("}")
    return "\n".join(lines)


def parse_bibtex(text: str) -> list[BibEntry]:
    """Parse a .bib string into structured BibEntry objects with Google Scholar links."""
    entries: list[BibEntry] = []
    pos = 0
    length = len(text)

    while pos < length:
        match = _ENTRY_START_RE.search(text, pos)
        if not match:
            break
        entry_type = match.group(1).lower()
        cite_key = match.group(2).strip()
        body_start = match.end()
        depth = 1
        idx = body_start
        while idx < length and depth > 0:
            if text[idx] == "{":
                depth += 1
            elif text[idx] == "}":
                depth -= 1
            idx += 1
        body = text[body_start : idx - 1]
        fields = _parse_fields(body)
        title = fields.get("title", "")
        venue = fields.get("journal") or fields.get("booktitle") or fields.get("publisher", "")
        clean_title = title.replace("{", "").replace("}", "")
        scholar_url = _scholar_search_url(clean_title or cite_key)

        entry = BibEntry(
            cite_key=cite_key,
            entry_type=entry_type,
            title=title,
            author=fields.get("author", ""),
            year=fields.get("year", ""),
            venue=venue,
            url=fields.get("url", ""),
            doi=fields.get("doi", ""),
            scholar_url=scholar_url,
            fields=fields,
        )
        entry.raw_bibtex = format_bibtex_entry(entry)
        entries.append(entry)
        pos = idx

    return entries


def serialize_bibtex(entries: list[BibEntry]) -> str:
    """Serialize a list of BibEntry items into a normalized .bib file string."""
    return "\n\n".join(format_bibtex_entry(e) for e in entries) + ("\n" if entries else "")


class ScholarBibClient:
    """Fetches official BibTeX from Google Scholar (Cite -> BibTeX) with polite rate-limiting."""

    def __init__(
        self,
        delay_range: tuple[float, float] = (2.0, 4.0),
        proxy: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.delay_range = delay_range
        self.proxy = proxy if proxy is not None else os.environ.get("LEAFGIT_SCHOLAR_PROXY")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept-Language": "en-US,en;q=0.9",
        }

    def _polite_sleep(self) -> None:
        lo, hi = self.delay_range
        if hi > 0:
            time.sleep(random.uniform(lo, hi))

    def _get_checked(self, client: httpx.Client, url: str) -> str:
        resp = client.get(url, headers=self._headers(), follow_redirects=True)
        if resp.status_code == 429:
            raise ScholarRateLimitError("Google Scholar rate limit (HTTP 429). Try later or proxy.")
        text = resp.text
        lowered = text.lower()
        if "not a robot" in lowered or "gs_captcha" in lowered or "/sorry/" in lowered:
            raise ScholarRateLimitError(
                "Google Scholar requested human verification (CAPTCHA). Configure a proxy or retry."
            )
        return text

    def search_and_fetch_bibtex(self, query: str) -> ScholarResult | None:
        """Query Google Scholar and fetch the official Cite -> BibTeX string."""
        scholar_url = _scholar_search_url(query)
        client_kwargs: dict[str, Any] = {"timeout": self.timeout}
        if self.proxy:
            client_kwargs["proxy"] = self.proxy

        with httpx.Client(**client_kwargs) as client:
            search_html = self._get_checked(client, scholar_url)
            cid_match = _CID_RE.search(search_html)
            if not cid_match:
                return None
            cid = cid_match.group(1)
            link_match = _PAPER_LINK_RE.search(search_html)
            paper_url = html.unescape(link_match.group(1)) if link_match else ""

            self._polite_sleep()
            cite_url = (
                f"https://scholar.google.com/scholar?q=info:{cid}:scholar.google.com/"
                "&output=cite&scirp=0&hl=en"
            )
            cite_html = self._get_checked(client, cite_url)
            bib_match = _BIB_LINK_RE.search(cite_html)
            if not bib_match:
                return None

            self._polite_sleep()
            bib_url = html.unescape(bib_match.group(1))
            bibtex = self._get_checked(client, bib_url).strip()

        parsed = parse_bibtex(bibtex)
        title = parsed[0].title if parsed else query
        return ScholarResult(
            title=title,
            bibtex=bibtex,
            scholar_url=scholar_url,
            paper_url=paper_url,
        )


class BibManager:
    """High-level manager for reading, normalizing, and syncing .bib files with Google Scholar."""

    def __init__(self, scholar_client: ScholarBibClient | None = None) -> None:
        self.scholar = scholar_client if scholar_client is not None else ScholarBibClient()

    def list_entries(self, bib_path: Path) -> list[BibEntry]:
        """Parse and return all BibTeX entries from bib_path."""
        if not bib_path.exists():
            return []
        return parse_bibtex(bib_path.read_text(encoding="utf-8", errors="replace"))

    def add_entry(self, bib_path: Path, raw_bibtex: str) -> BibEntry:
        """Parse and add (or update by cite_key) a BibTeX entry in bib_path."""
        parsed = parse_bibtex(raw_bibtex)
        if not parsed:
            raise ValueError("No valid BibTeX entry found.")
        new_entry = parsed[0]
        existing = self.list_entries(bib_path)
        by_key = {e.cite_key: e for e in existing}
        by_key[new_entry.cite_key] = new_entry
        bib_path.parent.mkdir(parents=True, exist_ok=True)
        bib_path.write_text(serialize_bibtex(list(by_key.values())), encoding="utf-8")
        return new_entry

    def delete_entry(self, bib_path: Path, cite_key: str) -> bool:
        """Delete a BibTeX entry by cite_key; return True if removed."""
        existing = self.list_entries(bib_path)
        remaining = [e for e in existing if e.cite_key != cite_key]
        if len(remaining) == len(existing):
            return False
        bib_path.write_text(serialize_bibtex(remaining), encoding="utf-8")
        return True

    def normalize_file(
        self,
        bib_path: Path,
        sync_scholar: bool = True,
        cite_key: str | None = None,
    ) -> dict[str, Any]:
        """Normalize formatting and optionally enrich entries from Google Scholar."""
        entries = self.list_entries(bib_path)
        updated: list[str] = []
        new_list: list[BibEntry] = []

        for entry in entries:
            if sync_scholar and (cite_key is None or entry.cite_key == cite_key):
                query = entry.title.replace("{", "").replace("}", "") or entry.cite_key
                res = self.scholar.search_and_fetch_bibtex(query)
                if res:
                    fetched = parse_bibtex(res.bibtex)
                    if fetched:
                        enriched = fetched[0]
                        # Always preserve original cite_key so \cite{...} in .tex never breaks
                        enriched.cite_key = entry.cite_key
                        if res.paper_url and not enriched.fields.get("url"):
                            enriched.fields["url"] = res.paper_url
                            enriched.url = res.paper_url
                        enriched.raw_bibtex = format_bibtex_entry(enriched)
                        new_list.append(enriched)
                        updated.append(entry.cite_key)
                        continue
            new_list.append(entry)

        bib_path.write_text(serialize_bibtex(new_list), encoding="utf-8")
        return {
            "total": len(new_list),
            "updated": updated,
            "sync_scholar": sync_scholar,
        }
