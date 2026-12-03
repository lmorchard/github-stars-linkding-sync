# Specification: `github-stars-linkding-sync`

> A focused CLI tool to synchronize GitHub starred repositories to a self-hosted Linkding bookmark instance with historical backdating, additive-only tagging, and separate bulk vs incremental write paths.

---

## 1. Motivation & Background

Les maintains starred repositories on GitHub representing tools, libraries, and research topics of interest. Synchronizing these to Linkding enables:
1. Unified full-text search across bookmarks and starred codebases (via Linkding and `linkding-ssg`).
2. Inclusion in the wider homelab knowledge architecture.

### Pitfalls in Pre-existing Tools (e.g. `marijnbent/linkding-github-stars`)
- **Missing `starred_at` timestamps**: Fetching `/user/starred` without the custom media header ignores when the user actually starred the repo. Creating bookmarks without `date_added` collapses decades of stars into a single timestamp, polluting the Linkding chronological stream.
- **Runaway bulk API writes**: Rapidly pushing hundreds or thousands of `POST /api/bookmarks/` calls overwhelms Linkding.
- **Uncontrolled `shared` flags**: Bookmarks inadvertently marked as shared can trigger feed syndication storms (e.g., `feed-to-mastodon`).
- **Forced LLM / AI dependencies**: Requiring external API keys and writing verbose generated summaries into notes when simple repo descriptions and topics suffice.
- **Full-scan pagination on every run**: Checking every historical star against Linkding every hour instead of using a high-water mark / early exit.

---

## 2. Architecture & Core Invariants

### 2.1 The Two Write Paths
Following `printables-linkding-sync`:
1. **Bulk Backlog Import (`emit`)**:
   - Queries GitHub for all starred repos with `starred_at`.
   - Generates a Netscape Bookmark HTML file where `ADD_DATE` is set to the Unix epoch of `starred_at`.
   - The user imports this file via Linkding's UI (`Settings -> Import`).
   - Linkding ingests hundreds of bookmarks safely without REST API rate limit or database lock contention.
2. **Incremental Sync (`apply`)**:
   - Designed for unattended execution via cron on `myriad-docker`.
   - Fetches recent stars (newest first).
   - Checks Linkding for existence (`GET /api/bookmarks/check/?url=...`).
   - Stops early when hitting repos already in Linkding or older than the high-water mark.
   - Throttled REST API writes (`POST /api/bookmarks/` for new items, `PATCH` for missing tags).
   - Capped by `--max-creates` (default: 25) to halt if an unexpectedly large backlog occurs.

### 2.2 Historical Backdating
GitHub API Endpoint: `GET /user/starred`
Header: `Accept: application/vnd.github.star+json`

Payload structure:
```json
{
  "starred_at": "2023-04-12T14:32:00Z",
  "repo": {
    "name": "...",
    "full_name": "owner/repo",
    "html_url": "https://github.com/owner/repo",
    "description": "...",
    "topics": ["python", "cli"],
    "language": "Python"
  }
}
```
- In bulk emit: `ADD_DATE="<unix_timestamp>"` in HTML.
- In incremental apply: `date_added="<iso8601_timestamp>"` in `POST /api/bookmarks/`.

### 2.3 Additive-Only Tagging & Taxonomy
- **Root Tags**: `github`, `github-star` (or configured via CLI/env).
- **Derived Tags**:
  - `language` (e.g., `python`, `go`, `rust`), lowercased and slugified.
  - Repository `topics`, normalized to lowercase slugs.
- **Safety Invariant**:
  - Tags are strictly additive (`existing_tags | desired_tags`).
  - Synced runs never remove hand-added tags.
  - Tag normalization collapses spaces and non-alphanumeric characters into single hyphens.

### 2.4 Description and Notes Policy
- `title`: `repository.full_name` (e.g. `lmorchard/printables-linkding-sync`).
- `description`: `repository.description` (trimmed to 1000 characters).
- `notes`: Markdown metadata block containing repository homepage, language, and topics (only filled if notes are empty).
- `shared`: Default `false` (configurable via `--shared` / `LINKDING_SHARED`).
- `unread`: Default `false` (configurable via `--unread` / `LINKDING_UNREAD`).

---

## 3. CLI Subcommands

- `fetch`: Fetch stars from GitHub and write to `stars.json`. Supports `--max-pages` and `--since`.
- `plan`: Read `stars.json`, query Linkding, and produce a dry-run diff (`create`, `update`, `unchanged`).
- `emit`: Read `stars.json`, check Linkding, and emit `github-stars-import.html` for bulk import (excluding URLs already in Linkding).
- `apply`: Read `stars.json`, execute incremental writes via Linkding API with `--max-creates` guard and `--throttle`.

---

## 4. Configuration Precedence

1. CLI arguments.
2. Environment variables (`GITHUB_TOKEN`, `LINKDING_URL`, `LINKDING_TOKEN`, `LINKDING_SHARED`, etc.).
3. `.env` file in the working directory.
4. Built-in defaults.
