"""Tag normalization and additive-only merge logic for GitHub stars sync."""

import re
from typing import Iterable, List, Set, Tuple

DEFAULT_ROOT_TAGS = ("github", "github-star")


def normalize_tag(name: str) -> str:
    """Convert an arbitrary topic, language, or label into a valid Linkding tag.

    Linkding tags cannot contain spaces. We lowercase, replace spaces and odd
    punctuation with hyphens, and collapse duplicate hyphens.
    """
    if not name:
        return ""
    tag = name.strip().lower()
    # Replace spaces and underscores with hyphens
    tag = re.sub(r"[\s_]+", "-", tag)
    # Strip any characters that aren't alphanumeric or allowed tag chars
    tag = re.sub(r"[^a-z0-9:_\-./+]", "", tag)
    # Collapse multiple hyphens
    tag = re.sub(r"-+", "-", tag)
    return tag.strip("-")


def tags_for_repo(
    repo: dict,
    root_tags: Iterable[str] = DEFAULT_ROOT_TAGS,
    include_language: bool = True,
    include_topics: bool = True,
) -> List[str]:
    """Derive full sorted list of tags for a repository.

    Includes root tags, language, and repository topics.
    """
    tags: Set[str] = set()
    for rt in root_tags:
        norm = normalize_tag(rt)
        if norm:
            tags.add(norm)

    if include_language and repo.get("language"):
        lang_tag = normalize_tag(repo["language"])
        if lang_tag:
            tags.add(lang_tag)

    if include_topics and repo.get("topics"):
        for topic in repo["topics"]:
            norm = normalize_tag(topic)
            if norm:
                tags.add(norm)

    return sorted(tags)


def merge_tags(
    existing: Iterable[str], desired: Iterable[str]
) -> Tuple[List[str], List[str], List[str]]:
    """Compute the tag list to write, additively.

    Returns (final_tags, added, already_present).

    Nothing is ever removed: hand-curated tags on Linkding bookmarks are
    strictly preserved.
    """
    existing_set = set(existing)
    desired_set = set(desired)
    added = sorted(desired_set - existing_set)
    already = sorted(desired_set & existing_set)
    final = sorted(existing_set | desired_set)
    return final, added, already
