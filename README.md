# Cover Letter Generator

Automatically generate tailored job application cover letters by analyzing job descriptions, matching against your resume and projects (GitHub repositories, a portfolio page, or a projects file), and emulating the style of your previous cover letters.

## Project Overview

This tool generates personalized cover letters that match your authentic writing voice. It analyzes job postings to extract requirements and themes, matches them against your resume and projects, and composes a cover letter that mirrors the tone, length, and style patterns from your sample letters.

The entire application runs within Claude Code using custom slash commands. The only external tools are the GitHub CLI (`gh`), used if you list GitHub as a project source, `curl`, used to fetch a portfolio page, and, for the optional PDF step, pandoc and a Chromium-based browser. All intermediate analysis is saved for transparency, so you can review exactly how your qualifications were matched and how the letter was composed.

## How It Works

The generator uses a four-stage pipeline to transform a job posting into a tailored cover letter:

```mermaid
flowchart LR
    A[Job Description] --> B[job-analyzer]
    B --> C[Job Analysis JSON]
    C --> D[resume-matcher]
    C --> E[project-scout]
    P[GitHub / Portfolio / Projects File] --> E
    D --> F[Resume Matches JSON]
    E --> G[Project Matches JSON]
    F --> H[letter-composer]
    G --> H
    I[Sample Letters] --> H
    H --> J[Cover Letter + Reasoning]
    
    style B fill:#e1f5ff
    style D fill:#e1f5ff
    style E fill:#e1f5ff
    style H fill:#e1f5ff
```

1. **job-analyzer**: Extracts requirements, culture signals, and key themes from the job posting
2. **resume-matcher**: Finds relevant experience and skills from your resume that match the job requirements
3. **project-scout**: Identifies projects that reinforce your qualifications, from the sources you list in `config.yaml`: GitHub repositories, a portfolio page, and/or a local projects file. A project found in more than one source becomes one entry (optional; skipped if no sources are configured)
4. **letter-composer**: Synthesizes everything into a final cover letter, matching the tone, length, and writing style from your sample letters

All intermediate analysis artifacts (JSON files) are saved to the output directory, giving you full visibility into how the letter was constructed.

## Setup Instructions

**Prerequisites:**
- Claude Code
- [GitHub CLI (`gh`)](https://cli.github.com/), installed and authenticated (`gh auth login`) — only needed if you list GitHub as a project source. If `gh` is missing or unauthenticated, the pipeline warns you and falls back to cached data in `cache/github/repos.json`, or skips that source if there is no cache.
- `curl` — only needed if you list a portfolio page as a project source (included with Git Bash, macOS and most Linux distributions).
- [`jq`](https://jqlang.org/) — optional; used to tidy the GitHub repository list. Without it, Claude assembles the list itself.
- [pandoc](https://pandoc.org/installing.html), Google Chrome, Microsoft Edge or Chromium, and [uv](https://docs.astral.sh/uv/) — only needed to render a final letter to PDF. Without them the markdown letter is still produced.

1. **Configure the tool:**
   - Copy `config.yaml.example` to `config.yaml` (it is gitignored, so your details stay local)
   - Under `project_sources`, list where your projects live (optional, but recommended):
     - `github` with your username
     - `url` for a portfolio page you publish
     - `file` for a local file describing your projects, with `notes` saying which parts are fair to quote
   - The example file explains each option. An older config with only `github_username` still works.

2. **Prepare your inputs:**
   - Add your resume(s) to `inputs/resumes/` folder (you can add multiple versions - the system will consolidate them automatically).
   - Add 2-10 sample cover letters to `inputs/sample_letters/` (the more samples, the better the style matching)
   - Add job descriptions to `inputs/jobs/{company}/` folder. You can use any filename (e.g., `job_description.md`, `job_description_BigTechCo.md`, `job_description_2024-01-15.md`). The system will prefer `job_description.md` if present, otherwise use any `.md` file found.

That's it! The tool is ready to use.

### Project Sources

The project-scout step looks for projects in the sources you list under `project_sources` in `config.yaml`. Use any combination:

```yaml
project_sources:
  - type: github
    username: "your-github-username"
  - type: url
    url: "https://example.com/portfolio/"
    notes: "Each project is one card; the Details section has the longer write-up."
  - type: file
    path: "path/to/projects.yaml"
    notes: "Only the title, summary and links fields are public."
```

| Type | Use it for | Fetched with | Cached |
|---|---|---|---|
| `github` | Your public repositories | `gh` | `cache/github/repos.json`, 24 hours |
| `url` | A portfolio or projects page you publish | `curl` | `cache/projects/`, 24 hours |
| `file` | A local file describing your projects (YAML, JSON or Markdown, any layout) | read directly | not cached |

- **`notes`** (optional, for `url` and `file`) tells the scout how to read that source: which parts are projects, and which fields are fair to quote in a letter. Use it when a file mixes public descriptions with private notes.
- **Duplicates are merged.** A portfolio entry that links to one of your repositories becomes a single project, and the letter cites the portfolio entry (including its `#anchor`, if the page gives each project an `id`).
- **Failures don't stop the run.** If a source can't be reached, the pipeline warns you, uses that source's cache if there is one, and continues with the others.
- **Defaults:** with no `project_sources`, a `github_username` setting (the older format) is used as a single GitHub source; with neither, the step is skipped and the letter draws on your resume alone.

Your `config.yaml` and the cached data under `cache/` are gitignored, so your sources and the fetched pages stay local.

## Usage

### Generate a Cover Letter

Run the command with the company name:

```
/generate-cover-letter {company}
```

For example:
```
/generate-cover-letter anthropic
```

The tool will:
- Analyze the job posting
- Match your resume and projects to the requirements
- Generate a cover letter matching your sample letter style
- Save everything to `outputs/{company}_{YYYY-MM-DD}/`

**Outputs include:**
- `cover_letter_{HH-MM}.md` - Your generated cover letter 
- `reasoning_{HH-MM}.md` - Explanation of content choices and style matching 
- `analysis/` - JSON files with all intermediate analysis (job requirements, resume matches, project matches)

### Refine a Cover Letter

The refinement stage is a **human-in-the-loop iteration process**—you review the generated letter, provide feedback based on your judgment and knowledge of the role, and the tool regenerates incorporating your guidance.

To iterate on a draft without re-analyzing everything:

1. Edit `outputs/{company}_{date}/feedback.md` with your refinement instructions
2. Run the refinement command:
   ```
   /refine-cover-letter {company} {date}
   ```

The tool will regenerate the cover letter using the existing analysis while incorporating your feedback and maintaining the style from your sample letters. Each refinement creates new timestamped files (e.g., `cover_letter_14-30.md`), preserving all previous versions.

### Render the Final Letter to PDF

When a run or refinement finishes, the tool asks whether the letter is final. Say yes and it renders the letter to a one-page PDF next to the markdown, using the **letter-renderer** skill. You can also run the script yourself on any letter:

```
uv run skills/letter-renderer/scripts/render_pdf.py outputs/{company}_{date}/cover_letter_{HH-MM}.md
```

The script converts the markdown with pandoc, prints it with headless Chrome, Edge or Chromium, and reports the page count, page size, links and embedded fonts. Each line break in the markdown is kept, so address blocks and signatures need no trailing spaces; a `# Your Name` heading at the top is styled as a letterhead.

The default stylesheet, `skills/letter-renderer/assets/letter.css`, is a plain US Letter business letter in system fonts. To use your own look, copy it to `inputs/styles/letter.css` (gitignored), edit the copy, and point `pdf.css` in `config.yaml` at it. The `pdf:` section of `config.yaml.example` also covers paper size (`letter` or `a4`), the output file name and the PDF's author.

