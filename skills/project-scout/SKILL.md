# Project Scout Skill

## Purpose

This skill finds projects that demonstrate skills relevant to the job requirements, so the cover letter can point to concrete work. Projects can come from three kinds of source, which the user lists in `config.yaml`:

- **github**: the user's public GitHub repositories
- **url**: a portfolio or projects web page the user publishes
- **file**: a local file describing the user's projects (YAML, JSON or Markdown)

The skill knows only these source *types*. Which sources a user has, and where they live, comes entirely from their `config.yaml`. Never assume a particular user's portfolio, site or file layout.

The same project often appears in more than one source (a portfolio card and the repository behind it). The output has **one entry per project**, with the duplicates merged.

## Input

**Primary Input File:** `outputs/{company}_{date}/analysis/job_analysis.json`

The structured job analysis from the job-analyzer skill: requirements (Technical Skills, Experience Level, Education, Certifications), culture signals, key themes and a summary of the role.

**Configuration:** `config.yaml`

- `project_sources` (optional): a list of sources, each with a `type` and that type's fields (see below)
- `github_username` (optional, older setting): used only when `project_sources` is absent

**Caches (optional):**
- `cache/github/repos.json`: previously fetched GitHub repository data
- `cache/projects/{slug}.html`: previously fetched portfolio pages

The company name and date are provided in the execution context.

## Output

**Output File:** `outputs/{company}_{date}/analysis/project_matches.json`

The output must be valid JSON conforming to `schemas/project-matches.json` (Draft 7 JSON Schema). Create the output directory if it doesn't exist.

**If no sources are configured at all, do not write the file** (see "Resolve the source list").

## Source Types

```yaml
project_sources:
  - type: github
    username: your-github-username
  - type: url
    url: https://example.com/portfolio/
    notes: "Optional: how to read this page"
  - type: file
    path: path/to/projects.yaml
    notes: "Optional: which fields are fair to use in a letter"
```

| Type | Fields | Fetched with | Cache |
|---|---|---|---|
| `github` | `username` (required) | `gh` CLI | `cache/github/repos.json`, reused for 24 hours |
| `url` | `url` (required), `notes` (optional) | `curl` | `cache/projects/{slug}.html`, reused for 24 hours |
| `file` | `path` (required), `notes` (optional) | read directly | none (the file is already local) |

`notes` is free text from the user telling you how to read their source: which parts are projects, which fields are public, what to ignore. Follow it. It is the only place source-specific knowledge belongs.

## Processing Instructions

### 1. Resolve the Source List

Read `config.yaml`, then decide which sources to use:

Use the first row that applies:

| Config | Sources used | Message to the user |
|---|---|---|
| `project_sources` non-empty and `github_username` also set | `project_sources` only | "Using project_sources; github_username is ignored when project_sources is set." |
| `project_sources` non-empty | exactly those | (none) |
| No `project_sources`, `github_username` set | one `github` source with that username | (none; this is the original behavior) |
| Neither, but `cache/github/repos.json` exists | one `github` source read from cache only | "No project sources configured; using cached GitHub data." |
| Neither, and no cache | none | "Skipping Project Scout: no project_sources or github_username configured." Write no output file and stop. |

An entry with an unknown `type` or a missing required field: warn ("Ignoring project source #N: {reason}") and continue with the rest. Mention it in the `summary`; it gets no `source_status` entry.

Record every valid source in the output's `source_status` array, with one of these statuses:

| Status | Meaning |
|---|---|
| `fetched` | Fresh data fetched on this run |
| `cached` | Cache under 24 hours old used; no fetch needed |
| `stale_cache` | Fetch failed; a cache 24 hours old or older was used instead |
| `read` | A `file` source was read |
| `failed` | Nothing could be gathered (fetch failed and no cache, or file missing) |

Put the cache age, HTTP status or failure reason in `note`.

### 2. Gather Projects from Each Source

Process each source independently. **A failure in one source never stops the others**: warn, fall back to that source's cache if there is one, otherwise mark it `failed` and continue.

**Never fail silently.** Whenever you use cached data instead of a fresh fetch, refresh a stale cache, or a source fails, tell the user which source, what happened, and the cache age.

#### Cache age (github and url)

Get a cache file's modification time in epoch seconds with `stat -c %Y {file} 2>/dev/null || stat -f %m {file}` (the first form is GNU/Git Bash, the second macOS) and compare it with `date +%s`.

- **Under 24 hours old:** fresh. Use it without fetching, status `cached`, and say "Using cached data for {source} (last updated: {timestamp})".
- **24 hours or older, or missing:** fetch. If the fetch succeeds, say "Refreshed {source} (cache was {age} old)". If it fails, use the old cache as `stale_cache` and warn with its age.

#### github

1. Check the cache age of `cache/github/repos.json`. If it is fresh, use it and skip to step 5.
2. Verify `gh` is available and authenticated: `gh auth status`.
   - If not: warn "WARNING: `gh` CLI is not available or not authenticated. Run `gh auth login` to enable GitHub fetches." Use `cache/github/repos.json` as `stale_cache` if it exists; otherwise mark the source `failed`.
3. Fetch as a single JSON array (`--slurp` combines the paginated pages and their per-item objects):
   ```bash
   gh api users/{username}/repos --paginate --jq '.[] | {name, description: (.description // ""), url: .html_url, language, stars: .stargazers_count, updated_at: .updated_at, fork}' | jq -s . > cache/github/repos.json.tmp
   ```
   If `jq` is not installed, drop `| jq -s .` and wrap the output lines in `[ ... ]` with commas yourself.
4. If the fetch succeeded and produced a non-empty array, move `repos.json.tmp` over `cache/github/repos.json` (`mkdir -p cache/github` first). If it failed, delete the `.tmp` file and fall back as in step 2.
5. For repositories whose name or description suggests they match the job, the README helps: `gh api repos/{username}/{repo}/readme --jq .content | base64 -d`.

Only public repositories are visible. Include forks only if their description or README shows work beyond the original; say so in the explanation.

GitHub returns `null` for some fields (e.g. `language` on repos with no code). **Omit null fields from the output** rather than writing `null`; the schema requires strings.

#### url

1. Build the cache slug from the URL's host and path: lowercase, every run of non-alphanumeric characters replaced by `-`, leading and trailing `-` trimmed. Example: `https://example.com/portfolio/` becomes `example-com-portfolio`.
2. If `cache/projects/{slug}.html` is fresh, use it. Otherwise fetch the raw page to a temporary file, so a failed fetch never overwrites a usable cache:
   ```bash
   mkdir -p cache/projects
   curl -sSL --max-time 30 -o cache/projects/{slug}.html.tmp -w "%{http_code}" "{url}"
   ```
   On HTTP 200, move `{slug}.html.tmp` over `{slug}.html`. On anything else, delete the `.tmp` file and treat the fetch as failed.
3. If the fetch failed: use the old cache as `stale_cache` if present (with a warning that gives its age). If there is no cache, fall back to the session's web-fetch tool if one is available, and warn: "Fetched {url} with a summarizing tool; card anchors and some links may be missing." If neither works, mark the source `failed`.
4. Read the HTML and identify the individual entries. Portfolio pages usually repeat one element per entry (an `<article>`, a card `<div>`, a section with a heading). Talks, write-ups and community work on the page count as projects too. For each entry, collect:
   - name, description and any detail text (including text inside `<details>` elements)
   - every link in the entry's element (repository, demo, paper, write-up)
   - the element's `id`, if it has one. The citation URL is then `{url}#{id}`; without an `id`, use the entry's own title link, or the page URL as a last resort.
   - any tags or categories shown on the card

Resolve relative links (`../projects/x/`, `/demo/`) against the page URL so every URL in the output is absolute. Ignore site navigation, headers, footers and asset links (fonts, icons, stylesheets).

#### file

1. Read the file at `path` (relative paths are relative to the project root). If it doesn't exist, warn and mark the source `failed`.
2. Identify the projects in it, whatever its structure, and follow `notes` on which fields to use. **If `notes` marks fields as private or not for publication, do not carry them into the output**: the letter composer will treat everything in `project_matches.json` as usable.
3. A file project's citation URL is its own primary link if it has one. A project with no link at all can still be matched: omit `url` for it, and the letter will describe it without a link.

### 3. Merge Duplicates Across Sources

Do this before scoring. Merging only joins entries from **different sources** (a portfolio card with a repository, a file entry with a card). Two cards on the same page stay separate even if they share a link.

An entry from one source and an entry from another are the same project when:

- one links to the other (a portfolio card's links include the repository URL), or
- a link matches after resolving redirects. Portfolio pages often use link shorteners (bit.ly, tinyurl, t.co, buff.ly, ow.ly and similar), so resolve any link on such a domain with `curl -sIL -o /dev/null -w "%{url_effective}" "{link}"` before comparing, or
- their names and descriptions clearly describe the same work.

A card linking to a repository owned by a *different* account (an organization or collaborator) does not merge with anything from the user's GitHub source; keep that link in the card's `links`.

When in doubt, keep entries separate and say so in the explanation.

Every entry, merged or not:
- `name`: the portfolio or file title when there is one (it is written for readers); otherwise the repository name
- `url`: the portfolio entry's URL (with its `#anchor`) when any source is a portfolio page; otherwise the repository URL
- `links`: every other URL for the project, with the source's own label where it has one (e.g. "Slides") and a short descriptive label otherwise (e.g. "GitHub repository"). Store links as the source shows them (short links stay short); resolve only to compare. Never store a URL that resolved to a login or auth page.
- `sources`: all source types it came from
- `description`: the card's or repository's summary, in the source's own words; use detail text (such as `<details>` content) for matching and `key_features`, not for `description`
- `language`, `stars`, `updated_at`: from the GitHub source, if there is one and the value isn't null

### 4. Match Projects to Job Requirements

For each project, analyze how well it demonstrates the job's requirements:

- **Technical skills**: languages, frameworks, tools and techniques named in the project's description, tags, details or README
- **Key themes**: the project's focus compared with the job's themes (e.g. a job emphasizing evaluation and a project built around an evaluation harness)
- **Experience level**: complexity, scale, real users or clients, and outcomes as signs of seniority
- **Domain**: projects in the employer's domain (libraries, healthcare, finance, ...) count even when the tech stack differs

Portfolio and file sources often describe outcomes and context that a repository doesn't. Use that evidence; it frequently matters more than language or star counts.

### 5. Calculate Relevance Scores

Score each project from 0 to 10:

- **9-10**: Directly demonstrates several required skills with strong evidence
- **7-8**: Demonstrates required or preferred skills with good evidence
- **5-6**: Demonstrates preferred or nice-to-have skills, or part of a required one
- **3-4**: Tangentially related
- **1-2**: Barely related
- **0**: Not relevant

**Include only projects scoring 3 or higher** in `matches`. The letter composer uses only the strongest few, and low scorers are noise. If many projects score 1-2, a sentence in the `summary` is enough.

Weigh: number of matched skills; priority of the matched requirements (required > preferred > nice-to-have); alignment with key themes; quality signals (documentation, recency, real-world use, stars); and how specific the match is.

### 6. Skill Mappings and Key Features

- For every included project, add `skill_mappings`: the job requirement, quoted as it appears in job_analysis.json, and how the project demonstrates it.
- For projects scoring 5 or higher, add `key_features`: specific implementations, architecture, scale, outcomes or notable achievements.

### 7. Summary

Write 2-3 sentences: how well the projects reinforce the candidate's qualifications, the main strengths they show, and notable gaps. Mention any source that failed or was skipped.

## Output Format Example

```json
{
  "matches": [
    {
      "project": {
        "name": "Collection Search Assistant",
        "url": "https://example.com/portfolio/#collection-search",
        "description": "Retrieval pipeline that answers patron questions from a library catalog, with cited sources",
        "sources": ["url", "github"],
        "links": [
          {"label": "GitHub repository", "url": "https://github.com/your-github-username/collection-search"},
          {"label": "Live demo", "url": "https://demo.example.com/search"}
        ],
        "language": "Python",
        "stars": 12,
        "updated_at": "2026-10-02T14:20:00Z"
      },
      "relevance": {
        "score": 9,
        "explanation": "Directly demonstrates the retrieval and evaluation work the role centers on, in the employer's own domain"
      },
      "skill_mappings": [
        {"skill": "Python", "how_it_demonstrates": "The pipeline and its evaluation scripts are written in Python"},
        {"skill": "Experience with search and retrieval systems", "how_it_demonstrates": "Built a retrieval stage over the catalog with cited answers"}
      ],
      "key_features": [
        "Every answer cites the catalog records it drew on",
        "Evaluation set built with reference librarians"
      ]
    }
  ],
  "source_status": [
    {"type": "github", "location": "your-github-username", "status": "cached", "note": "Cache 3 hours old"},
    {"type": "url", "location": "https://example.com/portfolio/", "status": "fetched"}
  ],
  "summary": "The projects strongly support the role's retrieval and evaluation requirements, with one directly in the library domain. No project shows the required cloud deployment experience."
}
```

## Execution Steps

1. Read `config.yaml` and resolve the source list (step 1). If there are no sources, tell the user, write nothing, and stop.
2. Read `outputs/{company}_{date}/analysis/job_analysis.json`.
3. Gather projects from each source (step 2), recording each source's status. Warn about every fallback or failure.
4. Merge duplicates across sources (step 3).
5. Score, map skills and list key features for each project (steps 4-6). Keep only projects scoring 3 or higher.
6. Write the summary (step 7).
7. Write `outputs/{company}_{date}/analysis/project_matches.json` and validate it against `schemas/project-matches.json`. Fix and re-validate if it fails.

## Edge Cases

- **Every configured source failed**: write the file with an empty `matches` array, a full `source_status`, and a summary saying no projects could be gathered and why.
- **Sources configured but nothing relevant**: empty `matches` array; the summary says the projects don't address this job's requirements.
- **A portfolio page built by JavaScript** (the fetched HTML has no project content): warn that the page's projects couldn't be read from its HTML, then try the session's web-fetch tool. If that fails too, mark the source `failed`.
- **Very old projects**: weigh recency; work from the last year or two counts more than work from many years ago.
- **Several projects show the same skill**: include all of them; they may show different aspects or levels.
- **Empty or minimal repositories**: score 1-3 unless their documentation demonstrates a specific skill.
