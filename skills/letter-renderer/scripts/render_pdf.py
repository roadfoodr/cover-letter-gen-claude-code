# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf", "pyyaml"]
# ///
"""Render a cover letter from markdown to a print-ready PDF.

markdown --pandoc--> standalone HTML (stylesheet embedded)
         --headless Chrome / Edge / Chromium--> PDF
         --PyMuPDF--> title/author metadata + checks (pages, size, links, fonts)

Run from the repository root:

    uv run skills/letter-renderer/scripts/render_pdf.py outputs/acme_2026-01-11/cover_letter_14-30.md

Options (each also settable under `pdf:` in config.yaml; the command line wins):
    --css PATH       stylesheet (default: skills/letter-renderer/assets/letter.css)
    --paper SIZE     letter or a4 (default: whatever the stylesheet's @page says)
    --out PATH       output file (default: from pdf.filename, else <letter name>.pdf
                     next to the markdown)
    --browser PATH   Chrome, Edge or Chromium executable (default: searched for)
    --force          overwrite an existing PDF

Needs pandoc (2.19+ preferred) and a Chromium-based browser. Exits non-zero
with a one-line reason if either is missing, so a calling pipeline can skip
the PDF step and carry on.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf
import yaml

REPO = Path(__file__).resolve().parents[3]
DEFAULT_CSS = REPO / "skills" / "letter-renderer" / "assets" / "letter.css"
PAPER = {"letter": ("letter", (612, 792)), "a4": ("A4", (595, 842))}
RUN_DIR = re.compile(r"^(?P<company>.+)_(?P<date>\d{4}-\d{2}-\d{2})$")


def fail(msg: str) -> None:
    sys.exit(f"FAILED: {msg}")


def load_config() -> dict:
    cfg = REPO / "config.yaml"
    if not cfg.exists():
        return {}
    data = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
    return data.get("pdf") or {}


def repo_path(value: str | os.PathLike) -> Path:
    p = Path(value).expanduser()
    return p if p.is_absolute() else (REPO / p)


def browser_candidates() -> list[Path]:
    system = platform.system()
    if system == "Windows":
        roots = [os.environ.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        rel = [r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
               r"Chromium\Application\chrome.exe"]
        return [Path(r) / x for r in roots if r for x in rel]
    if system == "Darwin":
        apps = ["Google Chrome.app/Contents/MacOS/Google Chrome",
                "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "Chromium.app/Contents/MacOS/Chromium"]
        return [Path("/Applications") / a for a in apps] + [Path.home() / "Applications" / a for a in apps]
    return []


def find_browser(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit).expanduser()
        if p.exists():
            return p
        fail(f"browser not found at {p}")
    for p in browser_candidates():
        if p.exists():
            return p
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                 "microsoft-edge", "msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return Path(found)
    fail("no Chrome, Edge or Chromium found; pass --browser or set pdf.browser in config.yaml")
    raise AssertionError  # unreachable


def pandoc_embed_flag() -> str:
    exe = shutil.which("pandoc")
    if not exe:
        fail("pandoc not found on PATH (https://pandoc.org/installing.html)")
    first = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    m = re.search(r"(\d+)\.(\d+)", first)
    version = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    # --embed-resources arrived in pandoc 2.19; older versions spell it --self-contained
    return "--embed-resources" if version >= (2, 19) else "--self-contained"


def output_path(md: Path, cfg: dict, cli_out: str | None) -> Path:
    if cli_out:
        return Path(cli_out).expanduser().resolve()
    m = RUN_DIR.match(md.parent.name)
    company, date = (m.group("company"), m.group("date")) if m else ("", "")
    when = dt.date.fromisoformat(date) if date else dt.date.today()
    fields = {
        "stem": md.stem,
        "company": company,
        "date": when.isoformat(),
        "mmddyy": when.strftime("%m%d%y"),
        "time": md.stem.removeprefix("cover_letter_"),
    }
    template = cfg.get("filename") or "{stem}.pdf"
    try:
        name = template.format(**fields)
    except KeyError as e:
        fail(f"pdf.filename uses unknown field {e}; available: {', '.join(fields)}")
    return (md.parent / name).resolve()


def to_html(md: Path, css: Path, paper: str | None, html: Path, workdir: Path) -> None:
    sheets = [css]
    if paper:
        override = workdir / "paper.css"
        override.write_text(f"@page {{ size: {PAPER[paper][0]}; }}\n", encoding="utf-8")
        sheets.append(override)
    cmd = ["pandoc", str(md), "-f", "markdown+hard_line_breaks", "-t", "html5", "-s",
           pandoc_embed_flag(), "--metadata", "pagetitle=Cover Letter", "-o", str(html)]
    for s in sheets:
        cmd += ["--css", str(s)]
    # run from the stylesheet's folder so relative url()s inside it resolve
    subprocess.run(cmd, check=True, cwd=css.parent)


def to_pdf(browser: Path, html: Path, pdf: Path, workdir: Path) -> None:
    result = subprocess.run(
        [str(browser), "--headless=new", "--disable-gpu", "--no-first-run",
         "--no-default-browser-check", f"--user-data-dir={workdir / 'profile'}",
         "--no-pdf-header-footer", f"--print-to-pdf={pdf}", html.as_uri()],
        capture_output=True, text=True,
    )
    if not pdf.exists():
        fail(f"browser produced no PDF (exit {result.returncode}): {result.stderr.strip()[-300:]}")


def finish(pdf: Path, md: Path, cfg: dict, paper: str | None) -> None:
    text = md.read_text(encoding="utf-8")
    m = RUN_DIR.match(md.parent.name)
    company = m.group("company").replace("_", " ") if m else ""
    author = cfg.get("author") or ""

    doc = pymupdf.open(pdf)
    meta = doc.metadata or {}
    meta.update(title=f"Cover Letter - {company}" if company else "Cover Letter",
                author=author, subject="Cover letter", creator="cover-letter-gen")
    doc.set_metadata(meta)
    doc.saveIncr()

    norm = lambda u: u.rstrip("/")  # noqa: E731  (Chrome adds a slash to bare hosts)
    md_urls = {norm(u) for u in re.findall(r"\]\((https?://[^)\s]+)\)", text)}
    pdf_urls = {norm(link["uri"]) for page in doc for link in page.get_links() if link.get("uri")}
    fonts = sorted({f[3].split("+")[-1] for page in doc for f in page.get_fonts()})
    w, h = round(doc[0].rect.width), round(doc[0].rect.height)
    pages = doc.page_count
    doc.close()

    print(f"PDF: {pdf}")
    print(f"  pages: {pages}  size: {w}x{h} pt")
    print(f"  links: {len(md_urls & pdf_urls)} of {len(md_urls)} from the markdown")
    print(f"  fonts: {', '.join(fonts) or '(none)'}")
    print(f"  title: {meta['title']}  author: {author or '(none)'}")

    warnings = []
    if pages > 1:
        warnings.append(f"{pages} pages; a cover letter usually fits on one (shorten it or tighten the CSS)")
    if paper and (w, h) != PAPER[paper][1]:
        warnings.append(f"page is {w}x{h} pt, expected {paper}")
    missing = md_urls - pdf_urls
    if missing:
        warnings.append(f"links missing from the PDF: {sorted(missing)}")
    for wmsg in warnings:
        print(f"WARNING: {wmsg}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("letter", type=Path, help="cover letter markdown file")
    ap.add_argument("--css")
    ap.add_argument("--paper", choices=sorted(PAPER))
    ap.add_argument("--out")
    ap.add_argument("--browser")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    md = args.letter.expanduser().resolve()
    if not md.is_file():
        fail(f"no such file: {md}")
    css = Path(args.css).expanduser().resolve() if args.css else (
        repo_path(cfg["css"]).resolve() if cfg.get("css") else DEFAULT_CSS)
    if not css.is_file():
        fail(f"stylesheet not found: {css}")
    paper = args.paper or cfg.get("paper")
    if paper and paper not in PAPER:
        fail(f"pdf.paper must be one of {', '.join(PAPER)}")
    out = output_path(md, cfg, args.out)
    if out.exists() and not args.force:
        fail(f"{out} already exists; pass --force to overwrite")
    browser = find_browser(args.browser or cfg.get("browser"))

    print(f"Letter: {md}")
    print(f"Style:  {css}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        html = work / "letter.html"
        to_html(md, css, paper, html, work)
        out.unlink(missing_ok=True)
        to_pdf(browser, html, out, work)
    finish(out, md, cfg, paper)


if __name__ == "__main__":
    main()
