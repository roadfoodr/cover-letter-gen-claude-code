# Letter Renderer Skill

## Purpose

This skill turns a finished cover letter (markdown) into a print-ready PDF for uploading to an application form or attaching to an email. It runs only once the user has said a letter is final; drafts are never rendered automatically.

The work is done by a reproducible script, so the same letter and stylesheet always give the same PDF:

```
uv run skills/letter-renderer/scripts/render_pdf.py outputs/{company}_{date}/cover_letter_{time}.md
```

## Requirements

- [pandoc](https://pandoc.org/installing.html) on `PATH` (2.19 or later preferred; older versions work)
- Google Chrome, Microsoft Edge or Chromium (found automatically on Windows, macOS and Linux; otherwise set `pdf.browser` or pass `--browser`)
- [uv](https://docs.astral.sh/uv/), which installs the script's two Python dependencies (`pymupdf`, `pyyaml`) on first run

If pandoc or a browser is missing the script exits with a one-line `FAILED: ...` reason. Report it to the user and skip the PDF; the markdown letter is still the deliverable.

## Input

- `outputs/{company}_{date}/cover_letter_{time}.md`: the letter the user approved
- `config.yaml` (optional), section `pdf:`:
  - `css`: path to the user's own stylesheet (relative to the repo root). Default: `skills/letter-renderer/assets/letter.css`
  - `paper`: `letter` or `a4`. Default: whatever the stylesheet's `@page` rule says (the default stylesheet uses US Letter)
  - `filename`: output name template. Fields: `{stem}` (letter file name without `.md`), `{company}`, `{date}` (`YYYY-MM-DD`, from the run folder), `{mmddyy}`, `{time}` (`HH-MM`). Default: `{stem}.pdf`
  - `author`: name written to the PDF's author metadata
  - `browser`: path to the browser executable, if it isn't found automatically

Command-line options (`--css`, `--paper`, `--out`, `--browser`) override the config. `--force` overwrites an existing PDF.

## Output

- `outputs/{company}_{date}/{filename}`: the PDF, next to the markdown it came from (or `--out`)
- A short report: pages, page size, how many of the letter's links survived, embedded fonts, title and author

## How the markdown is read

- Rendered with pandoc's markdown plus `hard_line_breaks`, so each line break in the file is a line break on the page. Address blocks and signature lines need no trailing spaces.
- A top-level `# Heading` is styled as a letterhead (the writer's name). A `---` rule separates the letterhead from the letter; a `---` at the very end of the file is not printed.
- Links stay clickable in the PDF.

## Execution Steps

1. Confirm which letter to render. It is normally the newest `cover_letter_{time}.md` in the run folder, but use the one the user names if they name one.
2. Run the script from the repository root:
   ```
   uv run skills/letter-renderer/scripts/render_pdf.py outputs/{company}_{date}/cover_letter_{time}.md
   ```
   If the script says the PDF already exists, ask the user before re-running with `--force`.
3. Read the report:
   - **More than one page:** tell the user. Suggest trimming the letter (through `feedback.md` and `/refine-cover-letter`) rather than shrinking the type.
   - **Links missing:** tell the user which ones.
   - **Fonts:** if the user's stylesheet names a font that isn't in the list, the browser substituted another one; say so.
4. Tell the user the PDF's path.

## Styling

The default stylesheet (`assets/letter.css`) is a plain business letter in system fonts that look the same on any machine. To match a personal look (your resume's fonts and colors, for example), copy it to a file outside the tracked files, such as `inputs/styles/letter.css` (gitignored), edit that copy, and set `pdf.css` in `config.yaml`. Keep `@page` in the stylesheet for paper size and margins.

## Edge Cases

- **Letter not inside an `outputs/{company}_{date}/` folder:** works; `{company}` is empty and `{date}`/`{mmddyy}` use today's date.
- **Stylesheet uses a font that isn't installed:** the browser falls back to another font silently. The report's font list shows what was actually embedded.
- **Letter runs to two pages:** the PDF is still written, with a warning.
