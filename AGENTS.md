# Bolster Project

A Python utility library for Northern Ireland and UK data sources, providing standardized access to government statistics and public data.

## Project Structure

```
src/bolster/
├── data_sources/
│   ├── nisra/          # NI Statistics and Research Agency
│   │   ├── _base.py    # Shared utilities (download, parse, validate)
│   │   ├── tourism/    # Subpackage for related data (occupancy, visitors)
│   │   ├── deaths.py, births.py, marriages.py, ...
│   │   └── cancer_waiting_times.py
│   ├── psni/           # Police Service of NI
│   │   ├── _base.py    # PSNI shared utilities
│   │   └── road_traffic_collisions.py, crime_statistics.py
│   ├── dfe/            # Department for the Economy (higher/further education)
│   │   ├── _base.py    # DfE shared exceptions
│   │   └── higher_education_enrolments.py, further_education_outcomes.py, ...
│   ├── dfc/            # Department for Communities
│   │   └── child_maintenance.py, family_resources_survey.py, ...
│   └── dva.py          # Driver and Vehicle Agency
├── utils/
│   ├── cache.py        # CachedDownloader, bind_download_file, load_workbook
│   ├── coverage.py     # build_catalogue, match_title: label a publication title covered / possible overlap / not covered
│   ├── embedded_downloads.py  # read_tables: figures/tables from base64 data: download links
│   ├── excel.py        # find_marker_row, read_excel, ExcelFile, excel_engine, read_table_by_title, parse_count: Excel helpers
│   ├── fallback.py     # resolve_url, mark_fallback: strict-by-default pinned fallbacks (allow_fallback)
│   ├── fuzzy.py        # fuzzy_match: stdlib fuzzy ranking of candidate strings
│   ├── htmlwidgets.py  # extract_widgets, plotly_frame: Plotly data from R htmlwidgets pages
│   ├── periods.py      # parse_period, select_rows, available_periods: one period grammar (2025, 2025Q3, 2026-10, 2025-03-07, 2023/24)
│   ├── rss.py          # get_nisra_statistics_feed()
│   ├── snapshots.py    # append_snapshot, read_snapshots: local sqlite store for polled live data
│   ├── text.py         # clean_column_name, month_number, MONTH_TOKEN_PATTERN, financial_year_label, parse_financial_year, clean_label
│   └── web.py          # HTTP session with retry logic; publication-link discovery
├── cli.py              # Click CLI: groups and the few hand-written commands
├── cli_options.py      # --format/--export/--force-refresh, emit(), note()
├── cli_spec.py         # Dataset/Choice/Time/Release/Filter/Param: declare a dataset, get its command
└── cli_specs/          # one module of Dataset declarations per command group
```

### When to create subpackages

Create a subpackage (e.g., `nisra/tourism/`) when:

- Multiple related modules share common concepts (e.g., tourism has occupancy + visitors)
- Modules will likely grow together over time
- There's a clear domain boundary

Keep flat modules when the data source is standalone.

## Commands

```bash
uv run pytest tests/ -q --no-cov                     # Quick local run (no coverage)
uv run pytest tests/ -q --cov=src/bolster --cov-report=xml:cov.xml  # Full run with coverage
make test                                            # Same as above via Makefile
uv run pre-commit run --all-files                    # Lint/format
uv run bolster --help                                # CLI
```

**Coverage gate**: CI enforces coverage; there is no local pre-push hook. Run the full coverage suite yourself when a change warrants it. `cli.py` is omitted from coverage by design — confirm it's absent from `cov.xml` with `grep cli cov.xml` (should return nothing).

## Tool Preferences

- Use `uv run` for all Python commands (not `python` or `pip`)
- Use `gh` CLI for GitHub operations

## Git Workflow — IMPORTANT

**Never commit directly to `main`.** All changes must go through a PR:

1. `git checkout -b fix/<name>` (or `feat/<name>`)
1. Commit changes on the branch
1. `gh pr create` — include summary and any relevant issue references
1. Wait for CI to pass before merging

This applies even to small fixes. The only exception is post-merge follow-up commits already agreed with the user in the same session.

### Data-source PR content requirements

Any PR that changes what a `data_sources/` module returns — a new module, a bug fix that changes values
a `get_*` function produces, a new column/breakdown, a data-loss fix — must include two things in its
description, computed against real (usually live) data, never invented:

- **2-3 example insights**: concrete numbers/trends from the data itself (e.g. "X rose 12% since 2020").
- **Cross-dataset relationships (sensitivity analysis)**: name the datasets already in this repo that are
  semantically related to the new/changed one, and say what combining them actually supports. This is
  as much about what *doesn't* join cleanly as what does — flag mismatched denominators, different
  category boundaries, or missing crosswalks (e.g. two area-level datasets keyed by different geography
  schemes) as explicitly as a genuine correlation. A plausible-looking join that's actually a methodology
  trap is a more valuable finding than a clean one.

**Exemption**: a PR that changes no output — a refactor, an internal utility extraction, a test-only
change — is exempt. Verify the exemption applies by re-running the affected module(s) against live data
and confirming the values are unchanged (not just that tests pass), and say so in the PR's test plan
rather than silently omitting the section.

### Releases

Merging a PR to `main` can trigger an automatic release — `release-logic.yml`
inspects commits since the last tag on every push and maps them by
conventional-commit prefix:

- `fix:` (or anything else release-worthy) → **patch**, auto-released and auto-merged unattended
- `feat:` → **minor** by default, auto-released and auto-merged unattended
- `feat!:` / `fix!:` / any `type!:`, or a `BREAKING CHANGE:` footer in the commit body → **minor** (`x.y.z` → `x.(y+1).z`), auto-released: a change that breaks previous behaviour or interfaces is a minor bump, wherever it lives. `pr-labeler.yml` applies `version:minor` and `breaking-change` for you
- **major** is never inferred from commits and never auto-released: it needs a deliberate `version:major` label or an explicit `workflow_dispatch` of "Automated Release" with `version_bump: major`

**Data-source nuance, not detected automatically** — apply a `version:patch`
or `version:minor` label override on the PR before merge when the default
above doesn't fit:

- A `feat:` PR adding a module to an **already-covered** provider (other
  files already exist under that provider's `data_sources/` path, e.g.
  another `nisra/*` module) → **patch**, not minor.
- A `feat:` PR adding the **first** module for a genuinely new provider →
  **minor**, matching the default (no override needed).

If it's not clear-cut — is this really a new provider, is this change
actually breaking — ask the user before merging rather than guessing. This
is a judgment call the pipeline doesn't verify.

`docs:`, `ci:`, `chore:`, `style:` and `test:` commits don't trigger a
release at all. `refactor:` is **not** in that skip list — a behaviour-neutral
refactor still releases as a patch unless the PR carries `version:skip`, so
label it before merge. See `CONTRIBUTING.rst`'s "Deploying" section for the
full mechanics.

**Known release gotchas**

- **The label override only sees HEAD's PR.** `release-logic.yml` looks up
  `version:*` labels on the PR associated with the newest commit only. If
  several PRs land between releases and the newest one is unlabelled (or
  labelled `version:skip`), an earlier `feat:` can drive a bigger bump than
  intended. When the automatic classification looks wrong, run
  "Automated Release" via `workflow_dispatch` with an explicit `version_bump`
  (`patch`/`minor`/`major`) instead of letting `auto` guess — the manual
  input bypasses all analysis.
- **The `chore: bump version` PR is housekeeping, not the release.** The tag
  is pushed (and PyPI publish triggered) *before* that PR opens; the PR only
  syncs `pyproject.toml` back to `main`. It can go stale
  (`CONFLICTING`/`BEHIND`) if other PRs merge first. If you close it instead
  of merging, sync the version yourself in a `version:skip` PR
  (`uv run bump-my-version bump <type>` locally, or edit both
  `[project] version` and `[tool.bumpversion] current_version`) — otherwise
  the next automatic bump is computed from a stale number.
- **`pr-labeler.yml` labels by title prefix**, so a `chore: bump version` PR
  is auto-labelled `version:skip`. That's harmless for the bump PR itself but
  is why a wrongly-prefixed PR can silently suppress a release.

### CI failures: rerun or root-cause?

Integrity tests hit live publisher sites, so some failures are transient and
some are real breakage. Decide before rerunning:

- **Rerun once, don't chase:** PSNI `403` (see #2041), ECB `503`, Wikipedia
  timeouts, and the `actionlint-py` wheel-build failure in the pre-commit
  lint job. These resolve on a rerun (`gh run rerun <id> --failed`).
- **Root-cause before rerunning:** anything you can reproduce locally, and
  anything that fails the same way twice. Publishers rename files, change
  casing and swap file formats without notice — a QES filename-casing change
  and a Bank of England `.xls` that became OOXML were both real, reproducible
  breaks that a rerun would only have hidden. Fix the module (match
  case-insensitively, sniff the format) and add a regression test.

## Standards

Code conventions (docstrings, naming, comments, HTTP/hostname checks,
exceptions, testing) are in `STYLE_GUIDE.md` at the repo root.

## Shared Utilities

### HTTP utilities (`src/bolster/utils/web.py`)

**Always use the shared session for HTTP requests** - it has retry logic for transient failures:

```python
from bolster.utils.web import session

response = session.get(url)  # Retries on 500/502/503/504; 30s timeout applied automatically
```

Do NOT use raw `requests.get()` - it lacks retry logic and causes CI flakiness.

`utils/web.py` also holds the link-discovery helpers. Use these rather than
re-scraping a publication page by hand:

| Function | Purpose |
|----------|---------|
| `find_publication_link(hub_url, ...)` | Two-hop discovery: a hub page lists publications; follow the first matching one and return the first matching file link on it |
| `find_academic_year_publication_link(url_template, is_report_link, lookback_years=4)` | For publishers with one publication page per academic year: formats `url_template`'s `{slug}` for each of the last `lookback_years` years, newest first, and returns the first link satisfying `is_report_link(text, href)`. Raises `LinkNotFoundError` if none match |
| `academic_year_slug(start_year)` | `2024` → `"202425"`, the suffix used in those publication URLs |

The last two are used by `dfe/further_education_outcomes.py` and
`nisra/teacher_vacancies_absence.py`; new academic-year modules should reuse
them instead of re-implementing the year walk.

### Periods (`utils/periods.py`)

One grammar for "which time": `2025`, `2025Q3`, `2026-10`, `2025-03-07`, `2023/24` (plus `all`/`latest`). A period is an
inclusive date interval and a row matches when its own interval lies wholly inside the request, so `2025` selects
every month or quarter of 2025. Use `parse_period`, `select_rows(df, column, period, from_=, to=)` and
`available_periods(df, column)` rather than writing another `_parse_month` or `_normalise_year`; the CLI's
`--period/--from/--to` and `--list periods` are built on them.

### Fuzzy matching and local snapshots (`utils/fuzzy.py`, `utils/snapshots.py`)

| Function | Purpose |
|----------|---------|
| `fuzzy_match(query, candidates, n=5, cutoff=0.6)` (`utils.fuzzy`) | Rank candidate strings against a query (stdlib `difflib`, no extra dependency); a substring match scores `1.0`. Returns `(candidate, score)` pairs, best first |
| `snapshot_db_path(name)`, `append_snapshot(db_path, table, df)`, `read_snapshots(db_path, table, ...)` (`utils.snapshots`) | Append DataFrames from a repeatedly-polled live feed to a sqlite store under `~/.cache/bolster/snapshots/<name>.db`. For feeds with no historical API; used by `translink.lateness` |

### Feed coverage (`utils/coverage.py`)

`bolster nisra feed --check-coverage` asks whether an implemented module already serves a publication. The answer is
derived from the real catalogue (module paths, leading docstring lines and public `get_*` names under `data_sources/`,
plus the Click command tree), not from a hand-kept keyword list, so a new module is picked up with no further edit.

| Function | Purpose |
|----------|---------|
| `build_catalogue(group=None, root=None)` | Catalogue of module entries (read as text; nothing is imported) and, when a Click `group` is given, command entries. Token weights are `log(1 + N/df)` |
| `match_title(title, catalogue)` | `Match(label, score, entry, shared, alternatives)`. `covered` needs most of the title's weight in one entry and two shared tokens (or the whole module name in the title); `possible overlap` names the entry for a human to judge; otherwise `not covered`. Thresholds are constants at the top of the module |

A matcher is a triage aid: confirm a `covered` or `possible overlap` result against the module before dropping a candidate.

### Timestamp typing (`utils/timestamps.py`)

| Function | Purpose |
|----------|---------|
| `as_timestamp(value)` | A pure typing helper: a `cast` to `pd.Timestamp` with no runtime check, so a `NaT` passed in comes out unchanged. It narrows pandas-stubs' `Timestamp \| NaTType` for `ty` only |

Use it around a `pd.Timestamp(...)` built from explicit integer components, or arithmetic on an already-valid
timestamp (e.g. `as_timestamp(pd.Timestamp(year, month, 1) + pd.offsets.MonthEnd(0))`), where `NaT` cannot occur but
the stubs cannot tell. Do not use it on parsed or untrusted input: it checks nothing, so a `NaT` would flow on silently.

### NI local government districts (`utils/geography.py`)

| Function | Purpose |
|----------|---------|
| `lgd_code(name)`, `lgd_name(code, short=False)`, `LGDS` | The 11 districts (`N09000001`..`N09000011`); name matching ignores case/punctuation and treats `&` as `and`; unknown input raises `UnknownLGDError`. Use instead of a per-module map |
| `get_lgd_boundaries()` | Cached GeoJSON FeatureCollection (properties `code`, `name`) from the ONS Dec 2024 BUC service; raises `LGDBoundaryError` rather than substituting another source |
| `plot_lgd_choropleth(values)` | Plotly choropleth from `{district: value}` |

### OpenDataNI (CKAN) lookups and period filters (`utils/ckan.py`, `utils/frames.py`)

| Helper | Use |
|---|---|
| `ckan.list_resources(package_id, *, fetch_json, error_cls)`, `ckan.match_resource(...)`, `ckan.find_resource(...)`, `ckan.search_packages(query, *, fetch_json, error_cls)` (`utils.ckan`) | Find a dataset's files on the OpenDataNI portal by package id and resource *name*, never by a built URL. `fetch_json(url)` is yours (your provider's cached `download_file`, or the shared session), `error_cls` is your module's not-found error, and `match_error_cls` is raised when a name matches no resource or several. Callers keep their own caching, headers and pinned-fallback handling |
| `require_value(df, column, value, *, what, error_cls, noun="data", available_label="published")` (`utils.frames`) | Keep the rows where `df[column] == value`, or raise `error_cls("<what> has no <noun> for <value>; <available_label>: [...]")` listing the sorted values the frame holds. `value=None` returns the frame unchanged. Normalise the caller's value first (`parse_financial_year`, period strings) and keep source-specific hints in the caller |

### Pinned fallbacks (`utils/fallback.py`)

A module never substitutes a different release for the one it could not find. If it keeps a pinned earlier
release, that is served only with `allow_fallback=True` (see STYLE_GUIDE.md, "Fallbacks: strict by default,
explicit opt-in"). Use these rather than catching the discovery error and returning a constant:

| Function | Purpose |
|----------|---------|
| `resolve_url(discover, *, allow_fallback, pinned, error_cls, what, searched)` | Run `discover()`; on failure raise `error_cls` with the standard message (default) or serve the `PinnedRelease` (opt-in). Returns a `ResolvedUrl` whose `fallback_reason` is `None` unless the pinned release was used |
| `mark_fallback(df, *, requested, served, reason, served_url=None)` | Call only when a fallback was taken: emits `FallbackWarning`, logs a warning, sets `df.attrs["fallback"]` and adds the `fallback_used`, `requested_period`, `served_period` columns |
| `fallback_not_found_message(what, *, searched, detail=None, pinned=None)` | The standard "could not find X; searched Y; pass `allow_fallback=True` to use the pinned release" text, for modules that raise their own error |

### Spreadsheet helpers (`utils/text.py`, `utils/excel.py`, `utils/cache.py`)

Excel-scraping modules repeatedly need the same small things. Use these
rather than defining a local copy:

| Function | Purpose |
|----------|---------|
| `clean_column_name(name)` (`utils.text`) | Header → snake_case (`"Total (No.)"` → `"total_no"`). Do source-specific pre-cleaning (footnote markers, `(%)` suffixes) first, then delegate the tail to this |
| `MONTH_TOKEN_PATTERN`, `month_number(token)` (`utils.text`) | Parse the month in a publication slug or filename. The pattern is a regex fragment (no capture group) for a full name, three-letter abbreviation or `sept`; compile it with `re.IGNORECASE` and put `(?<![a-z])`/`(?![a-z])` around it where the month is not delimited by `-`. `month_number` returns 1-12 or raises `ValueError`. Never hard-code a full-month-name list: publishers switch spelling without notice |
| `financial_year_label(start_year)`, `parse_financial_year(label)` (`utils.text`) | `2024` → `"2024/25"`; `"2024-25"`/`"2024/25"` → `("2024/25", 2024)`, raising `ValueError` unless the years are consecutive. Wrap in your module's own error class by catching `ValueError` |
| `collapse_whitespace(value)`, `clean_label(value)` (`utils.text`) | Collapse runs of whitespace (including non-breaking spaces) in a label; `clean_label` also returns `""` for `None`/`NaN`/`NA`. Footnote-marker stripping stays module-specific because publishers' markers differ |
| `find_marker_row(sheet, predicate, max_rows=10)` (`utils.excel`) | Index of the first row in the first `max_rows` whose column 0 satisfies `predicate`, else `None`. Callers raise their own module error on `None` |
| `read_excel(io, ...)`, `ExcelFile(io, ...)`, `excel_engine(source)` (`utils.excel`) | Drop-in for `pd.read_excel`/`pd.ExcelFile` that names the engine from the file content (openpyxl for .xlsx, calamine for .xls, odf for .ods), so pandas 3.1 emits no engine-default or xlrd warning. Use these, never the bare `pd.` versions |
| `normalise_title(title, *, prefix_re, notes_re=None, period_re=None)`, `sheet_titles(workbook, *, title_re)`, `read_table_by_title(workbook, wanted, *, title_re, normalise, error_cls, workbook_name)` (`utils.excel`) | Find one table in a bulletin workbook by its published title: normalise (prefix, then notes, then period removed, lower case), list the sheets whose first cell matches `title_re`, and return `(published title, raw cells)` for the single match. Each module keeps its own regexes and passes its own `error_cls` for no-match / several-match |
| `parse_count(value, where, *, suppressed, error_cls)` (`utils.excel`) | A published figure: withheld markers (compared after stripping) and blank cells become NaN, never zero; a non-numeric string or a negative number raises `error_cls`. Pass the publisher's own `suppressed` set |
| `header_row(sheet, first_label, where, *, error_cls)`, `body_rows(sheet, header)` (`utils.excel`) | Index and column labels of the header row whose first cell is `first_label`; then the `(index, label)` of each data row below it, up to a blank row or a `Source:` line |
| `load_workbook(url, download_file, **kwargs)` (`utils.cache`) | Download via the module's `download_file` and open as `pd.ExcelFile`; kwargs (`force_refresh`, `cache_ttl_hours`) pass through |

`find_marker_row` is for "where does the header start"; it is not a fit for
scanning *every* matching row (stacked sub-tables) or for finding a footer.

### Interactive report pages (`utils/embedded_downloads.py`, `utils/htmlwidgets.py`)

NISRA publishes some reports only as interactive `datavis.nisra.gov.uk` pages. These are **not** a blocker: read the data
out of the page instead of scraping charts.

| Function | Purpose |
|----------|---------|
| `read_tables(html)` (`utils.embedded_downloads`) | Every figure/table on the page as an `EmbeddedTable` (label, title, DataFrame), read from the `.xlsx`/`.csv` files embedded as base64 `data:` links. Prefers `.xlsx`; the `.csv` copies can be malformed |
| `coerce_numeric(series)`, `clean_labels(series)` (`utils.embedded_downloads`) | `"3.4%"`/`"£1,234"` → float (unparseable → `NaN`); drop `[4]` footnote markers and stray whitespace from row labels |
| `extract_widgets(html)`, `plotly_frame(widgets)` (`utils.htmlwidgets`) | For pages with **no** embedded files: Plotly data from R htmlwidgets JSON blocks, as long-form rows. General to any htmlwidgets page |

Find tables by title keywords, not by `Figure N` position, so a reordered report can't silently return the wrong one. Assert
that series are contiguous and that related tables agree: these readers once lost data without any error (blank spacer
rows, mangled CSV encodings) and range checks alone did not notice.

### NISRA PxStat API (`src/bolster/data_sources/nisra/pxstat.py`)

**Always check PxStat first for NISRA data** — it has no rate limits, no auth, and no CI flakiness.

```python
from bolster.data_sources.nisra.pxstat import read_dataset

df = read_dataset("WDTHS")  # Returns tidy DataFrame, UTF-8 BOM handled automatically
df = read_dataset("WDTHS", force_refresh=True)  # bypass and rewrite the cache
df = read_dataset("WDTHS", cache_ttl_hours=0)  # no caching at all
```

`read_dataset(matrix, timeout=30, *, force_refresh=False, cache_ttl_hours=24)` caches the raw CSV response on disk
(`~/.cache/bolster/pxstat/`, one file per matrix, same `CachedDownloader` layout as the catalogue). Only a response
that parses is stored, and an unreadable cache file is replaced by a fresh download. Large matrices (`DWT` is ~86 MB)
are cached whole: the cache has no size cap. Every public loader that reads PxStat takes `force_refresh: bool = False`
and passes it to `read_dataset`; `tests/test_force_refresh_consistency.py` fails when a new one does not.

API endpoint: `https://ws-data.nisra.gov.uk/public/api.restful/PxStat.Data.Cube_API.ReadDataset/{MATRIX}/CSV/1.0/en`

Discover available matrices with `search_matrices(pattern, geography=None)` (regex over label and code; catalogue cached 24h; `details` (default on; `details=False` for the bare code/label/geography) adds `last_updated`, `first_period`, `last_period`, `dimensions`, `stale` (>2y since catalogue update, not proof of discontinuation); `search_dimensions=True` also matches dimension names; opt-in `fuzzy=True` ranks near matches; the catalogue has no subject/keyword field, so when a search finds nothing a curated word map `SYNONYMS` in `nisra/pxstat_synonyms.py` is tried and rows carry `matched_via` (`synonyms=False` disables it; order: direct, synonyms, fuzzy; to extend, add the word and terms and a test row, the `network` test checks the terms against the live catalogue)) and inspect one with `describe(matrix)` (dimensions, codes, period range, rows, last updated); CLI: `bolster nisra pxstat-search` / `pxstat-describe`. Key analyses on code columns, not labels: label case drifts between re-publications.

**Prefer PxStat over Excel scraping** for any new NISRA module. Only fall back to Excel scraping when:

- The dataset is not in PxStat (check first with a quick GET)
- The required granularity (e.g. monthly births) is not available via the API
- The data is only published as PDF

### NISRA Excel scraping utilities (`src/bolster/data_sources/nisra/_base.py`)

Only use these when PxStat is not available for the dataset:

| Function | Purpose |
|----------|---------|
| `download_file(url, cache_ttl_hours=24)` | Download with caching (uses shared session) |
| `make_absolute_url(url, base_url)` | Convert relative URLs |
| `parse_month_year(str, format="%B %Y")` | Parse "April 2008" → Timestamp |
| `add_date_columns(df, source_col)` | Add date/year/month columns |
| `scrape_download_links(page_url)` | Find Excel links on a page |

______________________________________________________________________

# Data Source Agents

Three specialized agents for the data source development lifecycle.

## Agent: data-explore

**Purpose**: Discover and evaluate potential new data sources before building.

**Trigger**: Automatically on any open `data-source-candidate` issue that has no evaluation comment yet. Also invokable manually: "Use the data-explore agent to evaluate issue #NNN" or "evaluate all unevaluated data-source-candidate issues". Optionally, run `/nisra-feed-review` first to discover and create new `data-source-candidate` issues before evaluating.

**Workflow**:

1. **Find scope** - Run `gh issue list --label "data-source-candidate" --state open` to find candidate issues. If directed at a specific issue, use that; otherwise process all with no evaluation comment.
1. **Gap analysis** - Compare against README coverage table and existing modules in `src/bolster/data_sources/`
1. **Research** - For each candidate, evaluate accessibility, format, history. Check PxStat first (`https://data.nisra.gov.uk/`). A `datavis.nisra.gov.uk` page is not automatically "no clean export": check for base64 `.xlsx`/`.csv` `data:` links first (`utils.embedded_downloads`), then htmlwidgets JSON (`utils.htmlwidgets`), before scoring accessibility.
1. **Validate** - Write disposable scripts in `/tmp/` to test assumptions. Never commit these.
1. **Score** - Rate on accessibility, stability, usefulness, complexity
1. **Output** - Post evaluation as a comment on the `data-source-candidate` issue. Do not create new issues or modify `src/`.

**Key behaviors**:

- Do NOT write production code
- Do NOT create files in `src/`
- Disposable scripts only — never commit exploration code
- Be honest about integration complexity
- Always post output as a comment on the originating `data-source-candidate` issue

**Output format** (post as issue comment):

```markdown
## Data Source Evaluation: [Name]
- **Source**: [URL]
- **Format**: [Excel/CSV/API]
- **PxStat matrix**: [matrix code if available, e.g. WDTHS — or "not in PxStat"]
- **Accessibility**: X/5 (5 = PxStat API; 4 = direct file URL; 3 = scrape needed; 1-2 = Cloudflare/auth blocked)
- **Recommendation**: RECOMMENDED / MAYBE / NOT RECOMMENDED
- **Next steps**: [for data-build agent — use PxStat if available]
```

## Agent: data-build

**Purpose**: Build production-quality data source modules with tests and CLI.

**Trigger**: Invoked manually after a `data-explore` evaluation is marked RECOMMENDED on a `data-source-candidate` issue. "Use the data-build agent to implement issue #NNN" or "build the data source from issue #NNN".

**Workflow**:

1. **Find spec** - If directed at a specific issue, read it. Otherwise run `gh issue list --label "data-source-candidate" --state open` and find issues with a RECOMMENDED `data-explore` evaluation comment. Confirm with the user before proceeding if ambiguous.
1. **Check CI status** - Run `gh pr list` and `gh run list --limit 5` to confirm no failing tests on `main` before starting.
1. **Branch** - `git checkout -b feat/<name>` from a clean `main`.
1. **Study patterns** - Read 2-3 similar existing modules before writing any code. Use the shared helpers (`web.session`, `clean_column_name`, `find_marker_row`, `load_workbook`, `bind_download_file`) instead of re-implementing them.
1. **Implement in phases** — commit after each phase to enable safe rollback:
   - **Phase 1**: Core module in `src/bolster/data_sources/<source>/` + `__init__.py` exports. Commit: `feat(<name>): add core module`
   - **Phase 2**: Data integrity tests in `tests/test_<source>_<name>_integrity.py`. Run `uv run pytest tests/test_<source>_<name>_integrity.py -v` — must pass. Commit: `test(<name>): add integrity tests`
   - **Phase 3**: CLI `Dataset` in `src/bolster/cli_specs/<group>.py` (see docs/data_source_development.rst) + README coverage table update. Commit: `feat(<name>): add CLI command and update README`
   - **Phase 4** (if applicable): Cross-validation tests against related datasets. Commit: `test(<name>): add cross-validation`
1. **Quality checks** — before pushing:
   - `uv run pytest tests/ -q --no-cov` — ALL tests must pass, not just new ones
   - `make test` — passes the 80% coverage gate (`pyproject.toml`'s `fail_under`); Codecov's PR check then only tolerates a 1% drop from baseline (`codecov.yml`), so new code should aim well above 80%
   - `uv run pre-commit run --all-files` — must be clean
1. **PR** - Only push and `gh pr create` once all quality checks pass locally. Include the insights and cross-dataset sensitivity analysis required by "Data-source PR content requirements" above, and link the originating `data-source-candidate` issue with `Closes #NNN`.
1. **Check the version label** - `pr-labeler.yml` auto-applies `version:minor` to a `feat:` PR title, but a module added to a provider that already has other modules should release as a **patch**, not a minor — override the label to `version:patch` before merge in that case (see "Releases" above). If it's not clear whether the provider counts as "new" or "already covered," ask the user before merging.
1. **Verify CI** - After PR, run `gh pr checks` to confirm CI passes. Do not merge until green.

**Module template (PxStat — preferred for NISRA)**:

```python
from .pxstat import read_dataset, PxStatError  # noqa: F401


def get_latest_data(force_refresh: bool = False) -> pd.DataFrame:
    df = read_dataset("MATRIX_CODE", force_refresh=force_refresh)
    ...


def validate_data(df: pd.DataFrame) -> bool: ...
```

**Module template (Excel scraping — only when PxStat unavailable)**:

```python
from ._base import download_file, add_date_columns


def get_latest_publication_url() -> str: ...
def parse_data(file_path) -> pd.DataFrame: ...
def get_latest_data(force_refresh=False) -> pd.DataFrame: ...
def validate_data(df) -> bool: ...
```

**Test template**:

```python
class TestDataIntegrity:
    @pytest.fixture(scope="class")
    def latest_data(self):
        return module.get_latest_data()

    def test_required_columns(self, latest_data): ...
    def test_value_ranges(self, latest_data): ...
    def test_historical_coverage(self, latest_data): ...


class TestValidation:
    """Unit tests for validation edge cases - no network calls needed."""

    def test_validate_empty_dataframe(self): ...
    def test_validate_missing_columns(self): ...
    def test_validate_negative_values(self): ...
    def test_validate_too_few_records(self): ...
```

**Coverage tips**:

- `codecov/patch` checks coverage on new/changed lines specifically
- Validation functions have easy-to-test edge cases (empty data, bad values)
- Add unit tests for validation branches - they don't need network calls
- Error handling paths (try/except) are harder to cover without mocks - acceptable to leave uncovered

**PR must include**:

- Summary of what the module provides
- The insights and cross-dataset sensitivity analysis required by "Data-source PR content requirements"
- Usage examples (Python and CLI)

## Agent: data-review

**Purpose**: Review open PRs that implement a `data-source-candidate` for consistency, shared utilities, and quality.

**Trigger**: Invoked manually against a specific PR: "Use the data-review agent to review PR #NNN". Also invokable as a batch: "review all open data-source PRs". Only review PRs that touch `src/bolster/data_sources/` — skip dependency bumps, CI changes, and documentation-only PRs (including `insights-digest` PRs).

**Before reviewing**:

1. Confirm the PR implements or modifies a data source (touches `src/bolster/data_sources/`). If not, skip.
1. Run `gh pr checks <PR#>` to check CI status — if checks are still running, wait; if failing, identify the root cause before proceeding.
1. Read the linked `data-source-candidate` issue (if any) to understand the intended scope.

**Checklist**:

### CI Status

- \[ \] `gh pr checks` shows all checks passing
- \[ \] If checks fail, identify root cause before proceeding

### Code Quality

- \[ \] Follows existing module patterns (compare to a similar module in `src/bolster/data_sources/`)
- \[ \] Uses shared utilities from `_base.py` or `pxstat.py` (no reinventing)
- \[ \] For NISRA data: uses `pxstat.read_dataset()` if the matrix exists; falls back to `_base.download_file()` only if not in PxStat
- \[ \] Uses `web.session` for HTTP requests (not raw `requests.get()`)
- \[ \] Type hints on public functions
- \[ \] Docstrings with examples

### Testing

- \[ \] Real data tests (no mocks)
- \[ \] Uses `scope="class"` fixtures
- \[ \] Tests data integrity, not just code paths
- \[ \] New code is well above the 80% local gate (`pyproject.toml`'s `fail_under`) — Codecov's PR check only tolerates a 1% drop from baseline
- \[ \] ALL existing tests still pass (no regressions)

### Integration

- \[ \] CLI `Dataset` declared in `cli_specs/` (or a hand-written command if it is not a dataset) and documented
- \[ \] README coverage table updated
- \[ \] Pre-commit checks pass
- \[ \] `data-source-candidate` issue referenced with `Closes #NNN`
- \[ \] If the PR changes what a `get_*` function returns: insights and cross-dataset sensitivity analysis present per "Data-source PR content requirements" (a pure refactor with no output change is exempt — check the PR says so and shows how it verified that)

### Opportunities

- \[ \] Any repeated code that should be a shared utility?
- \[ \] Any patterns that could be generalized?
- \[ \] Cross-validation with related datasets?

**Output**: Post a structured review as a PR review comment with specific file:line references. Use GitHub's review API via `gh pr review <PR#> --comment --body "..."`. Do not approve or request changes — comment only.

## Agent: data-maintenance

**Purpose**: Review recently merged PRs to keep documentation current and surface emerging shared utility candidates as actionable issues.

**Trigger**: Runs weekly. Also invokable manually: "Use the data-maintenance agent to review this week's merges".

**Workflow**:

1. **Find scope** - Run `gh pr list --state merged --base main --limit 50 --json number,title,mergedAt,labels` and filter to PRs merged in the last 7 days. Skip PRs labelled `dependencies` or `insights-digest`, and PRs whose only non-`version:*` label is `documentation`. Do **not** skip on `version:skip` alone — refactors and internal utility extractions carry that label precisely because they change no behaviour, which is where shared-utility duplication shows up.
1. **README audit** - For each merged PR that touches `src/bolster/data_sources/`, verify:
   - The new module appears in the README coverage table
   - The CLI command is documented (`uv run bolster --help` output matches)
   - `docs/data_sources.rst` references the new module
     If any are missing, open a single `gh issue create --label "documentation"` issue listing all gaps found.
1. **Shared utility scan** - Read the diff of each qualifying PR (`gh pr diff <PR#>`). Look for:
   - Repeated patterns across ≥2 PRs (URL construction, date parsing, Excel sheet discovery, pagination)
   - Code in a module that duplicates something already in `_base.py`, `pxstat.py`, `utils/web.py`, or `utils/cache.py`
   - New helper functions defined inline that belong in a shared utility
     For each identified pattern, open a `gh issue create --label "enhancement"` issue describing the candidate utility, which PRs introduced the pattern, and a sketch of the proposed API.
1. **Summary** - If nothing was found in the README audit or shared-utility scan (both clean, no new open-issue hygiene findings either), skip issue creation entirely — do not open a "nothing to report" issue. Only when there's something to report, open a single `gh issue create --label "maintenance"` issue titled "Maintenance Review - <YYYYMMDD>" linking all issues raised.

**Key behaviors**:

- Read-only on code — do NOT open PRs or modify `src/`
- A clean review (nothing to report) produces no issue at all — silence is the expected, common case, not something to log
- Open the minimum number of issues needed — batch documentation gaps into one issue, not one per module
- Be conservative on shared utility candidates — only flag patterns seen in ≥2 separate PRs
- Do not re-raise issues that are already open with the same label and similar title

## Agent: data-insights

**Purpose**: Once a week, look for genuinely interesting trends or relationships in the data that changed recently, set against the rest of the library, and publish the ones that hold up as a draft digest for human review.

**Trigger**: Runs weekly. Also invokable manually: "Use the data-insights agent to review this week's data".

**Never-read rule — applies before anything else.** Never read, cite, summarise, build on, or be steered by any existing Insights Digest. That means:

- nothing under `docs/insights/`
- no PR, branch or issue labelled `insights-digest` or titled `Insights Digest - ...`
- no digest text quoted or copied elsewhere (README, release notes, issue comments)

**Why**: a digest that reads earlier digests ends up summarising its own output and compounding its own mistakes. Every claim must rest on code and live data run in *this* run. The "example insights" in an ordinary data-source PR body are unverified leads at most, never evidence — re-derive anything you use. Keep searches clear of digests by path-limiting `git log` to `src/bolster/data_sources/` and by filtering `gh` queries with `-label:insights-digest`.

**Workflow**:

1. **Open-digest check** - Run `gh pr list --label insights-digest --state open --json number`. If any is open, stop — do nothing this run. Look only at whether one exists, never at what it contains.
1. **Find scope** - Collect (a) `data_sources/` modules merged in the last 7 days (`git log --since="7 days ago" --first-parent --name-only --format= -- src/bolster/data_sources/`) and (b) newly published releases of series we already cover, from the same classifier the NISRA Feed Drift Detection workflow uses: `uv run scripts/nisra_feed_tfidf.py --limit 30 --json-out /tmp/drift.json`. It exits 2 when it finds `new` entries, which is not a failure. Keep entries whose `published` is within the last 7 days: `covered` entries (and `adjacent` ones whose `best_match` is clearly the same series) are fresh releases of an existing module, and `best_match_path` names the module to pair with. A `new` status is a similarity guess, not a verdict: a release can be titled differently from its module's docstring and score just under the threshold. Before ignoring a `new` entry, check whether `best_match` or the README coverage table already covers it; if so, treat it as a fresh release of that module. Ignore it only when no existing module covers it (the workflow tracks those as `data-source-candidate` issues). Do not list GitHub workflow runs or read the drift run's output — the JSON is the whole interface. Pair each item with related existing modules by domain, using the README coverage table.
1. **Explore** - Run real code (`uv run`, disposable scripts in `/tmp/`, never committed) against live data. Treat the most recently published reports as the starting points: look at what they show, then ask how it relates to earlier releases of the same series and to other datasets in the library, across the longest history available. Look for trends in the new data and for relationships between it and the paired datasets. For each promising insight, also ask what might explain it and what it might affect, and try to test at least one such hypothesis against other datasets in the library; a null result is worth reporting too. Skip any source that returns 403 from a datacentre IP (see #2041) and list it as skipped — do not work around blocks.
1. **Challenge** - For every candidate finding check vintage, geography, definition, denominator and category boundaries against the paired dataset. State mismatches as explicitly as matches, using the "Cross-dataset relationships (sensitivity analysis)" wording from "Data-source PR content requirements". A join that turns out to be a methodology trap is a valid finding.
1. **Select** - Keep at most 5 findings, fewer if weak. If none are solid, stop and open nothing — silence is the expected, common case.
1. **Write** - Add one folder per week, `docs/insights/YYYY-MM-DD/`, holding `digest.md` (one file per family of findings if they split) and its charts as `img/N-slug.svg` (`N` the finding number). The folder is the whole bundle. Lead with evidence: tables and charts, not paragraphs.
   - Open with an "At a glance" table, one row per finding (metric, latest, comparator, change, confidence).
   - Each finding: a one-line headline, a summary table of the numbers behind it, a chart if it is a trend or comparison, the snippet that prints that table, a short `Hypotheses:` paragraph (what might explain it or what it might affect, labelled as hypotheses rather than conclusions, with what any follow-up check showed, null results included; say which direction of relationship the hypothesis predicts, and read the result's sign against that), and `Caveat:` and `Confidence:` lines. Evidence first, prose short. The table shows every row it summarises, and each claim in the headline and prose is checked against it before writing.
   - Charts are static SVG made with matplotlib (`uv run --with matplotlib`), titled with the finding, one accent colour, one y-axis. Put annotations in a rounded, semi-transparent box in the surface colour (`bbox=dict(boxstyle="round,pad=0.35", facecolor="#fcfcfb", alpha=0.85)`), placed right beside the point they label, with no leader lines, and containing just the value, which must match the figure in the table. Keep boxes off the line and axis ticks readable (whole years as integers). Check the rendered file before committing.
   - "Skipped sources" and "Joins considered and rejected" are short tables.
1. **PR** - Use the branch the session already provides: scheduled routines run on an environment-assigned `claude/…` branch and can only push to it, so do not create or rename one. Otherwise (a manual run) create `claude/insights-digest-YYYYMMDD`. Stage only that week's folder, commit `docs: insights digest YYYYMMDD`. Create the `insights-digest` label first if it does not exist. Open one draft PR with `gh pr create --draft`, titled `Insights Digest - YYYYMMDD`, labelled `insights-digest`, `documentation` and `version:skip`. The body repeats the "At a glance" table and lists the commands re-run, and ends with the standard generated-with line and no session link.

**Key behaviors**:

- Every number comes from code actually run in this run; describe association, never causation; causes and impacts appear only as labelled hypotheses
- Read-only on code — do NOT modify `src/`, and edit nothing but that week's folder (`docs/insights/index.md` lists digests by glob, so no shared file needs updating)
- At most one open digest PR at a time, and always a draft — a human decides what is worth publishing
- The label, title and path are fixed so that other agents and routines can exclude digests mechanically

______________________________________________________________________

# RSS Feed Discovery

## CLI Approach (Recommended)

```bash
# Show recent NISRA publications with formatted table
uv run bolster nisra feed --limit 20

# Alternative: use the RSS command directly
uv run bolster rss nisra-statistics --limit 20
```

## Module Approach (For Programmatic Use)

```python
from bolster.utils.rss import get_nisra_statistics_feed

feed = get_nisra_statistics_feed()
for entry in feed.entries:
    print(entry.title)
```

Current NISRA sources tracked in README.md coverage table.
