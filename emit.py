"""Netscape Bookmark HTML generator for Linkding bulk import.

Preserves historical star timestamps via ADD_DATE (Unix epoch seconds).
Linkding's UI importer (Settings -> Import) reads ADD_DATE and tags.
"""

import html
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Set


def parse_timestamp(ts: Optional[str]) -> int:
    """Parse an ISO 8601 timestamp string into Unix epoch seconds.

    Falls back to current time if absent or malformed.
    """
    if not ts:
        return int(datetime.now(timezone.utc).timestamp())
    try:
        # Handle '2023-04-12T14:32:00Z' or with offset
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return int(dt.timestamp())
    except (ValueError, TypeError):
        return int(datetime.now(timezone.utc).timestamp())


def write_netscape_html(
    out_path: str,
    items: Iterable[dict],
    folder_name: str = "GitHub Stars",
    exclude_urls: Optional[Set[str]] = None,
) -> Dict[str, int]:
    """Write items to Netscape Bookmark HTML format.

    Each item is expected to have:
      - url (str)
      - title (str)
      - tags (list of str)
      - starred_at (optional iso8601 str)
      - description (optional str)
    """
    excluded = exclude_urls or set()
    emitted = 0

    lines = [
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
        "<TITLE>Bookmarks</TITLE>",
        "<H1>Bookmarks</H1>",
        "<DL><p>",
        f'    <DT><H3 ADD_DATE="{int(datetime.now(timezone.utc).timestamp())}">{html.escape(folder_name)}</H3>',
        "    <DL><p>",
    ]

    for item in items:
        url = item["url"]
        if url in excluded:
            continue

        title = html.escape(item.get("title") or url)
        epoch = parse_timestamp(item.get("starred_at"))
        tag_str = html.escape(",".join(item.get("tags") or []))
        desc = html.escape(item.get("description") or "").replace("\n", " ")

        # Netscape standard link format with Linkding tags attribute
        link_line = f'        <DT><A HREF="{html.escape(url)}" ADD_DATE="{epoch}" TAGS="{tag_str}">{title}</A>'
        lines.append(link_line)
        if desc:
            lines.append(f"        <DD>{desc}")
        emitted += 1

    lines.extend([
        "    </DL><p>",
        "</DL><p>",
        "",
    ])

    content = "\n".join(lines)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(content)

    return {"emitted": emitted, "bytes": len(content.encode("utf-8"))}
