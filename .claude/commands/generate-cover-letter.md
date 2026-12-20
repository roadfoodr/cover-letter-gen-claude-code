# Generate Cover Letter

## Arguments
- `$COMPANY`: Company name (required) - maps to `inputs/jobs/{company}/`

## Execution Steps

### Step 1: Setup and Validation

1. Read `config.yaml` and note which project sources are configured (`project_sources`, or the older `github_username`)
   - If neither is configured, issue an informational message: "No project sources configured. Will check for cached GitHub data; if unavailable, pipeline will proceed with resume matching only."
2. Get the current date in `YYYY-MM-DD` format
3. Get the current time in `HH-MM` format (24-hour format, e.g., `14-30` for 2:30 PM)
4. Create output directory structure: `outputs/{company}_{date}/analysis/`
5. Verify that `inputs/jobs/{company}/` directory exists
   - If it doesn't exist, stop execution and inform the user
6. Verify that at least one `.md` file exists in `inputs/jobs/{company}/` (excluding `.example` files)
   - If no job description files are found, stop execution and inform the user
   - Note: The system will prefer `job_description.md` if present, otherwise use any `.md` file found
7. Verify that `inputs/resumes/` directory exists
   - If it doesn't exist, stop execution and inform the user
8. Verify that at least one `.md` file exists in `inputs/resumes/` (excluding `resume.md.example` if present)
   - If no resume files are found, stop execution and inform the user
9. Check that at least one sample letter exists in `inputs/sample_letters/`
   - If none exist, warn the user but continue (style matching will be limited)

### Step 2: Job Analysis

1. Read and follow the instructions in `skills/job-analyzer/SKILL.md`
2. Find and read a job description file from `inputs/jobs/{company}/` directory:
   - Prefer `job_description.md` if present
   - Otherwise, use any other `.md` file found (excluding `.example` files)
   - Preferred naming convention: `job_description_{company}_{MMYY}.md` (e.g., `job_description_dpr_0326.md`)
3. Perform the analysis according to the skill instructions
4. Write the output to `outputs/{company}_{date}/analysis/job_analysis.json`
5. Validate the output JSON against `schemas/job-analysis.json` (Draft 7 JSON Schema)
   - If validation fails, fix the output and re-validate before proceeding

### Step 3: Resume Matching

1. Read and follow the instructions in `skills/resume-matcher/SKILL.md`
2. Read all resume files from `inputs/resumes/` directory (excluding `resume.md.example` if present)
3. Consolidate all resume files into a unified view (as specified in the skill instructions)
4. Read the job analysis from `outputs/{company}_{date}/analysis/job_analysis.json` (created in Step 2)
5. Perform the matching analysis according to the skill instructions
6. Write the output to `outputs/{company}_{date}/analysis/resume_matches.json`
7. Validate the output JSON against `schemas/resume-matches.json` (Draft 7 JSON Schema)
   - If validation fails, fix the output and re-validate before proceeding

### Step 4: Project Scout

1. Read and follow the instructions in `skills/project-scout/SKILL.md`
2. Resolve the project sources from `config.yaml` as the skill describes:
   - `project_sources` if present; otherwise `github_username` as a single GitHub source; otherwise cached GitHub data if it exists
   - If there are no sources and no cache, issue the message "Skipping Project Scout: no project sources configured" and skip this step entirely (do not create `project_matches.json`)
3. Gather projects from each source (GitHub repositories, portfolio pages, local project files), using and refreshing caches as the skill describes
   - If a source fails, warn the user, fall back to its cache if there is one, and continue with the other sources
4. Read the job analysis from `outputs/{company}_{date}/analysis/job_analysis.json` (from Step 2)
5. Merge projects that appear in more than one source, then score them against the job according to the skill instructions
6. Write the output to `outputs/{company}_{date}/analysis/project_matches.json`
7. Validate the output JSON against `schemas/project-matches.json` (Draft 7 JSON Schema)
   - If validation fails, fix the output and re-validate before proceeding

### Step 5: Letter Composition

1. Read and follow the instructions in `skills/letter-composer/SKILL.md`
2. Read the required analysis JSONs:
   - `outputs/{company}_{date}/analysis/job_analysis.json` (required)
   - `outputs/{company}_{date}/analysis/resume_matches.json` (required)
   - `outputs/{company}_{date}/analysis/project_matches.json` (optional - only if it exists)
3. Read all sample letters from `inputs/sample_letters/` directory
4. Check if `outputs/{company}_{date}/feedback.md` exists:
   - If it exists, read it and incorporate feedback into the composition
   - If it doesn't exist, proceed without feedback
5. Perform the letter composition according to the skill instructions
   - **CRITICAL**: The skill emphasizes PRIMARY EMPHASIS on matching tone, length, and style from sample letters
   - Ensure style matching is achieved, not just attempted
   - **NOTE**: The timestamp `{time}` (from Step 1) should be used for the output filenames
6. Write the cover letter to `outputs/{company}_{date}/cover_letter_{time}.md`
7. Write the reasoning document to `outputs/{company}_{date}/reasoning_{time}.md`
8. Optionally create metadata JSON conforming to `schemas/composed-letter.json` if desired

### Step 6: Summary and Completion

1. Print a summary of the execution:
   - Company name and date
   - Paths to all generated files:
     - `outputs/{company}_{date}/cover_letter_{time}.md`
     - `outputs/{company}_{date}/reasoning_{time}.md`
     - `outputs/{company}_{date}/analysis/job_analysis.json`
     - `outputs/{company}_{date}/analysis/resume_matches.json`
     - `outputs/{company}_{date}/analysis/project_matches.json` (only if it exists)
   - Which project sources were used, and any that were skipped, failed or served from a stale cache
   - If project matching was skipped, note this in the summary
2. Count and display the word count of the generated cover letter
3. Confirm that all outputs were successfully created and validated

### Step 7: Offer a PDF

1. Ask the user whether this letter is final and should be rendered to PDF, or whether they want to refine it first (`/refine-cover-letter {company} {date}`). Wait for the answer; never render a draft without being asked.
2. If they say yes, read and follow `skills/letter-renderer/SKILL.md` to render `outputs/{company}_{date}/cover_letter_{time}.md`, then report the PDF's path and any warnings (more than one page, missing links, substituted fonts).
3. If pandoc or a browser is missing, report the script's reason and stop there; the markdown letter is complete on its own.

## Error Handling

- If any step fails, stop execution and clearly report the error
- If validation fails at any step, attempt to fix the output before stopping
- If required input files are missing, provide clear guidance on what needs to be created
- If a project source fails (GitHub API, portfolio fetch, missing file), use that source's cached data if available, otherwise warn and continue with the remaining sources

## Notes

- All JSON outputs must strictly conform to their respective schemas
- The pipeline is designed to be reproducible: same inputs should produce similar outputs
- All intermediate analysis artifacts are saved for transparency and debugging
- The output directory structure follows the pattern: `outputs/{company}_{date}/`

