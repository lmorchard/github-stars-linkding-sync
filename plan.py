"""Diffing engine and plan generator.

Compares fetched GitHub stars against existing Linkding bookmarks:
- `create`: Starred repos missing from Linkding.
- `update`: Repos already in Linkding that need missing tags added or description filled.
- `unchanged`: Repos already in Linkding with all desired tags and description present.
"""

import sys
from typing import Dict, Iterable, List, Optional
from linkding import Client
from tagging import merge_tags, tags_for_repo


def format_notes(repo: dict) -> str:
    """Format standard metadata block for bookmark notes."""
    lines = ["### GitHub Repository"]
    if repo.get("language"):
        lines.append(f"- Language: {repo['language']}")
    if repo.get("homepage"):
        lines.append(f"- Homepage: {repo['homepage']}")
    if repo.get("stargazers_count"):
        lines.append(f"- Stars: {repo['stargazers_count']:,}")
    return "\n".join(lines)


def build_plan(
    repos: Iterable[dict],
    client: Client,
    check_limit: Optional[int] = None,
    root_tags: Iterable[str] = ("github", "github-star"),
    bulk_prefetch: bool = False,
) -> Dict[str, List[dict]]:
    """Build diff plan against Linkding.

    Returns dict with keys: 'create', 'update', 'unchanged'.
    When bulk_prefetch=True, fetches existing github bookmarks in batched pages
    up front to build a local URL index, turning O(N) API calls into O(pages).
    """
    plan: Dict[str, List[dict]] = {
        "create": [],
        "update": [],
        "unchanged": [],
    }

    url_index: Optional[Dict[str, dict]] = None
    if bulk_prefetch:
        print("Prefetching existing GitHub bookmarks from Linkding...", file=sys.stderr)
        existing_all = client.fetch_all_bookmarks(query="https://github.com")
        url_index = {
            b.get("url", "").rstrip("/").lower(): b
            for b in existing_all
            if b.get("url")
        }
        print(f"Loaded {len(url_index)} existing GitHub bookmarks into memory.", file=sys.stderr)

    checked = 0
    total = len(repos) if hasattr(repos, "__len__") else None
    for repo in repos:
        if check_limit and checked >= check_limit:
            break
        checked += 1
        if not bulk_prefetch and checked % 50 == 0:
            total_str = f"/{total}" if total else ""
            print(f"  checked {checked}{total_str} bookmarks against Linkding...", file=sys.stderr)

        url = repo["url"]
        desired = tags_for_repo(repo, root_tags=root_tags)
        title = repo.get("full_name") or repo.get("name") or url
        desc = repo.get("description") or ""
        notes = format_notes(repo)
        starred_at = repo.get("starred_at")

        if url_index is not None:
            existing = url_index.get(url.rstrip("/").lower())
        else:
            existing = client.check(url)
        if not existing:
            plan["create"].append({
                "url": url,
                "title": title,
                "tags": desired,
                "description": desc,
                "notes": notes,
                "starred_at": starred_at,
            })
            continue

        existing_tags = existing.get("tag_names") or []
        existing_desc = existing.get("description") or ""
        existing_notes = existing.get("notes") or ""

        final_tags, added_tags, _ = merge_tags(existing_tags, desired)
        desc_to_add = desc if (not existing_desc and desc) else ""
        notes_to_add = notes if (not existing_notes and notes) else ""

        if added_tags or desc_to_add or notes_to_add:
            plan["update"].append({
                "id": existing["id"],
                "url": url,
                "title": existing.get("title") or title,
                "tags": final_tags,
                "added_tags": added_tags,
                "description": desc_to_add,
                "notes": notes_to_add,
            })
        else:
            plan["unchanged"].append({
                "id": existing["id"],
                "url": url,
                "title": existing.get("title") or title,
            })

    return plan


def summarize_plan(plan: Dict[str, List[dict]]) -> Dict[str, int]:
    return {
        "create": len(plan["create"]),
        "update": len(plan["update"]),
        "unchanged": len(plan["unchanged"]),
    }
