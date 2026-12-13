#!/usr/bin/env python3
"""Regenerate search.json from the static HTML files in this repository.

Scans every post (YYYY/MM/slug/) and top-level page (slug/) under the
repository root, extracts title / date / category / excerpt, and writes
search.json sorted newest-first.

- Posts: date and category come from the <time> and category link in
  the article's <p class="meta">.
- Pages: category is '固定ページ'. Pages carry no date in their HTML,
  so the date is kept from the previous search.json when the URL is
  already known, and falls back to the file's modification date for
  brand-new pages.
- Excerpt: the text of the <p> elements inside <main>, joined and
  truncated to 200 characters.

Run on every push by the GitHub Actions deploy workflow, so the search
index always matches the deployed pages.
"""
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "search.json"
EXCERPT_LEN = 200

POST_RE = re.compile(r"^(\d{4})/(\d{2})/([^/]+)/index\.html$")
TIME_RE = re.compile(r"<time>([^<]+)</time>")
META_CAT_RE = re.compile(r'<p class="meta">.*?<a href="/category/[^"]+/">([^<]+)</a>', re.S)
H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)
MAIN_RE = re.compile(r"<main>(.*?)</main>", re.S)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"[ \t\n\r\f\v\xa0]+")


def clean(text: str) -> str:
    text = TAG_RE.sub("", text)
    text = html.unescape(text)
    return WS_RE.sub(" ", text).strip()


def excerpt_of(main_html: str) -> str:
    # Drop the title, the date/category line and the prev/next pager;
    # everything else in <main> is searchable body text (pages keep
    # their text directly in <article>, not wrapped in <p>).
    text = re.sub(r"<h1[^>]*>.*?</h1>", " ", main_html, flags=re.S)
    text = re.sub(r'<p class="meta">.*?</p>', " ", text, flags=re.S)
    text = re.sub(r'<nav class="pager">.*?</nav>', " ", text, flags=re.S)
    text = clean(text)
    if len(text) > EXCERPT_LEN:
        return text[: EXCERPT_LEN - 1].rstrip() + "…"
    return text


def main() -> int:
    old = {}
    if OUT.exists():
        try:
            old = {e["url"]: e for e in json.loads(OUT.read_text(encoding="utf-8"))}
        except (json.JSONDecodeError, KeyError):
            old = {}

    entries = []
    for path in sorted(ROOT.rglob("index.html")):
        rel = path.relative_to(ROOT)
        if rel.parts[0] in (".git", ".github"):
            continue
        m = POST_RE.match(str(rel))
        if m:
            from urllib.parse import quote

            url = (
                f"/{m.group(1)}/{m.group(2)}/{quote(m.group(3), safe='')}/"
            )
            is_post = True
        elif len(rel.parts) == 2 and rel.parts[0] != "category":
            url = f"/{rel.parts[0]}/"
            is_post = False
        else:
            continue  # home, category archives, pagination leftovers

        text = path.read_text(encoding="utf-8")
        title_m = H1_RE.search(text)
        title = clean(title_m.group(1)) if title_m else path.parent.name
        main_m = MAIN_RE.search(text)
        main_html = main_m.group(1) if main_m else ""

        time_m = TIME_RE.search(text)
        if time_m:
            date = time_m.group(1).replace("/", "-")
        elif url in old:
            date = old[url]["date"]
        else:
            import datetime

            date = datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()

        cat_m = META_CAT_RE.search(text)
        category = clean(cat_m.group(1)) if cat_m else "固定ページ"

        entries.append(
            {
                "title": title,
                "url": url,
                "date": date,
                "category": category,
                "excerpt": excerpt_of(main_html),
            }
        )

    entries.sort(key=lambda e: (e["date"], e["url"]), reverse=True)
    OUT.write_text(
        json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {OUT} ({len(entries)} entries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
