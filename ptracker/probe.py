"""Check data sources from a machine that can reach them, and write a readable report.

    python -m ptracker.probe report.md                        # every adapter in config/sources.toml
    python -m ptracker.probe report.md --urls probe/urls.txt  # also describe pages/files (discovery)

Run by hand on GitHub via .github/workflows/probe.yml ("Check data sources"). Nothing is written to the
database; adapters run as they would in an update, but their records are only summarised.
"""
from __future__ import annotations

import io
import sys
import traceback
import zipfile
from collections import Counter
from pathlib import Path

import httpx

from .ingest.adapters import REGISTRY
from .ingest.base import USER_AGENT, Fetcher
from .pipeline import load_config

KINDS = ("sources", "instruments", "metrics", "donations", "promises")


def probe_adapters(cfg: dict) -> list[str]:
    out = []
    for name, section in cfg.items():
        if name not in REGISTRY or not isinstance(section, dict):
            continue
        out.append(f"## {name} (enabled = {section.get('enabled', True)})\n")
        try:
            batch = REGISTRY[name](section, Fetcher(name, offline=False)).run()
        except Exception as e:   # report it and carry on with the next source
            out.append(f"**Crashed:** `{type(e).__name__}: {e}`\n```\n{traceback.format_exc()[-1500:]}\n```\n")
            continue
        out.append("Records: " + ", ".join(f"{k} {len(getattr(batch, k))}" for k in KINDS) + "\n")
        out += [f"- fetched `{r['url']}` -> HTTP {r['status']}" for r in batch.raw[:8]]
        for kind in KINDS:
            out += [f"- {kind[:-1]}: `{str(rec)[:300]}`" for rec in getattr(batch, kind)[:3]]
        out.append("\nErrors: " + ("none" if not batch.errors else
                                   "\n" + "\n".join(f"- {e}" for e in batch.errors[:15])) + "\n")
    return out


def _zip(body: bytes) -> list[str]:
    z = zipfile.ZipFile(io.BytesIO(body))
    names = z.namelist()
    if any(n.startswith("xl/") for n in names):
        return _xlsx(body)
    out = ["Zip contents: " + ", ".join(f"`{n}`" for n in names[:60])]
    for n in [n for n in names if n.lower().endswith(".csv")][:15]:
        head = z.open(n).read(6000).decode("utf-8-sig", "replace").splitlines()[:3]
        out.append(f"\n`{n}` first lines:\n```\n" + "\n".join(h[:500] for h in head) + "\n```")
    return out


def _xlsx(body: bytes) -> list[str]:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(body), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets[:8]:
        rows = list(ws.iter_rows(max_row=8, values_only=True))
        out.append(f"\nSheet `{ws.title}`:\n```\n" + "\n".join(str(r)[:500] for r in rows) + "\n```")
    return out


def _html(body: bytes) -> list[str]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(body, "lxml")
    title = soup.title.get_text(strip=True) if soup.title else ""
    links = [(a.get_text(" ", strip=True)[:80], a.get("href")) for a in soup.find_all("a", href=True)]
    keys = ("csv", "xlsx", "zip", "download", "rss", "feed", "bill", "api", "data", "report")
    wanted = [l for l in links if any(k in (l[1] or "").lower() or k in l[0].lower() for k in keys)][:50]
    classes = Counter(c for tag in soup.find_all(True) for c in (tag.get("class") or []))
    # the first few links that look like individual bills, with their parent elements, to pick selectors
    bills = [a for a in soup.find_all("a", href=True) if "bill" in a.get_text(" ", strip=True).lower()][:4]
    shapes = []
    for a in bills:
        p = a.parent
        chain = []
        for _ in range(3):
            if p is None:
                break
            chain.append(f"{p.name}.{'.'.join(p.get('class') or [])}")
            p = p.parent
        shapes.append(f"- `{a.get_text(' ', strip=True)[:90]}` href `{a['href'][:120]}` inside {' < '.join(chain)}")
    return [f"Title: {title}", "\nLinks that look like data, feeds, bills or reports:",
            *[f"- [{t}] `{h}`" for t, h in wanted],
            "\nExample bill links and their containers:", *shapes,
            "\nMost common CSS classes: " + ", ".join(f"`{c}`x{n}" for c, n in classes.most_common(30)),
            "\nText sample:\n```\n" + soup.get_text(" ", strip=True)[:1500] + "\n```"]


def describe(url: str, client: httpx.Client) -> list[str]:
    out = [f"### {url}\n"]
    try:
        r = client.get(url)
    except Exception as e:
        return out + [f"Request failed: `{type(e).__name__}: {e}`\n"]
    ctype = r.headers.get("content-type", "")
    out.append(f"HTTP {r.status_code} · `{ctype}` · {len(r.content):,} bytes · final URL `{r.url}`\n")
    body = r.content
    try:
        if body[:2] == b"PK":
            out += _zip(body)
        elif "json" in ctype:
            out.append("```\n" + body[:3000].decode("utf-8", "replace") + "\n```")
        elif "csv" in ctype or url.lower().split("?")[0].endswith(".csv"):
            out.append("```\n" + "\n".join(l[:500] for l in body[:6000].decode("utf-8-sig", "replace").splitlines()[:4]) + "\n```")
        elif "xml" in ctype or "rss" in ctype or body.lstrip()[:5] == b"<?xml":
            out.append("```\n" + body[:2500].decode("utf-8", "replace") + "\n```")
        else:
            out += _html(body)
    except Exception as e:
        out.append(f"(could not inspect the body: `{type(e).__name__}: {e}`)")
    out.append("")
    return out


def main(argv: list[str]) -> None:
    dest = Path(argv[0] if argv else "probe-report.md")
    lines = ["# Data source check\n", f"User agent: `{USER_AGENT}`\n", "# Sources in config/sources.toml\n"]
    lines += probe_adapters(load_config())
    if "--urls" in argv:
        urls = [u.strip() for u in Path(argv[argv.index("--urls") + 1]).read_text().splitlines()
                if u.strip() and not u.lstrip().startswith("#")]
        lines.append("\n# Pages and files\n")
        with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=90, follow_redirects=True) as client:
            for u in urls:
                lines += describe(u, client)
    dest.write_text("\n".join(lines))
    print(f"wrote {dest} ({len(lines)} lines)")


if __name__ == "__main__":
    main(sys.argv[1:])
