# GitHub Stars to Linkding Sync (`github-stars-linkding-sync`)

A lean, robust CLI tool and scheduled daemon runner to synchronize your GitHub starred repositories into a self-hosted [Linkding](https://linkding.link/) bookmark instance.

Built to run alongside other homelab bookmark sync CLIs (such as `printables-linkding-sync` and `linkding-wishlist-ssg`) on `myriad-docker`.

---

## Features & Design Principles

1. **True Historical Backdating (`starred_at`)**:
   By querying GitHub with `Accept: application/vnd.github.star+json`, this tool extracts the actual timestamp when you starred each repository (`starred_at`). Both the Netscape HTML importer and API creator preserve this date (`date_added`), preventing your Linkding chronological stream from collapsing years of stars into a single moment.
2. **Two Distinct Write Paths**:
   - **`emit` (Bulk backlog import)**: Emits a Netscape Bookmark HTML file with `ADD_DATE` for Linkding's UI importer (`Settings -> Import`). Safely handles thousands of stars without API rate limits or database locks.
   - **`apply` (Incremental steady-state sync)**: Intended for hourly/daily cron. Scans recent stars, performs check queries, and adds new stars with a safety tripwire (`--max-creates 25`).
3. **Additive-Only Tagging**:
   Tags are merged additively (`existing | desired`). It derives `github`, `github-star`, the repository language, and repository topics, but **never removes** tags you hand-curated in Linkding.
4. **Configurable Syndication Flags**:
   Supports explicit `--shared` and `--unread` flags (and environment variables) so you control whether bookmarks enter public feeds or unread triage queues.
5. **Lightweight & Self-Contained**:
   Built with Python standard library modules (`urllib.request`). No heavy framework dependencies or external API overhead.

---

## Configuration (`.env`)

Create a `.env` file in the project directory:

```env
GITHUB_TOKEN=ghp_yourPersonalAccessTokenHere
LINKDING_URL=http://myriad-docker:19090
LINKDING_TOKEN=yourLinkdingApiTokenHere

# Optional overrides:
# LINKDING_SHARED=false
# LINKDING_UNREAD=false
```

### GitHub Token Permissions
A classic or fine-grained personal access token with:
- **`starring:read`** (or `Starring: Read` on fine-grained tokens).

---

## Usage Workflow

### 1. One-Time Historical Backlog Import

```bash
# 1. Fetch all your GitHub stars
python3 sync.py fetch --out stars.json

# 2. Preview what would be created or updated in Linkding
python3 sync.py plan --in stars.json

# 3. Emit a Netscape Bookmark HTML file (excludes any URLs already in Linkding)
python3 sync.py emit --in stars.json --out github-stars-import.html

# 4. In Linkding UI: Settings -> Import -> Upload github-stars-import.html
```

### 2. Ongoing Scheduled Sync (Cron on `myriad-docker`)

Deploy the directory to `myriad-docker` (e.g. `~/docker/github-stars-linkding-sync/`) and add an entry to your crontab:

```cron
# Run daily at 02:15 UTC
15 2 * * * /home/lmorchard/docker/github-stars-linkding-sync/run.sh >> /home/lmorchard/.local/log/github-stars-linkding-sync.log 2>&1
```

Or run `apply` directly:

```bash
python3 sync.py fetch --max-pages 1 --out stars-recent.json
python3 sync.py apply --in stars-recent.json --apply --max-creates 25
```

---

## File Structure

- `SPEC.md` — Complete architectural specifications and data contracts.
- `github.py` — GitHub Starred Repos API client (with `Accept: application/vnd.github.star+json`).
- `linkding.py` — Linkding REST API client (`check`, `create`, `patch`).
- `tagging.py` — Tag normalization and additive union merge logic.
- `plan.py` — Diff engine (categorizes items into `create`, `update`, `unchanged`).
- `emit.py` — Netscape Bookmark HTML generator with `ADD_DATE` timestamps.
- `sync.py` — Main CLI dispatch.
- `run.sh` — Deployment runner for cron.
- `test_sync.py` — Unit tests.
