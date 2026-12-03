"""Minimal Linkding REST client: read, check, create, patch."""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

# Default to internal container endpoint on myriad-docker
DEFAULT_BASE = "http://myriad-docker:19090"
USER_AGENT = "github-stars-linkding-sync/0.1"
TIMEOUT = 30

# Load local .env if present
_ENV_PATH = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH) as _fh:
        for _line in _fh:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ[_k.strip()] = _v.strip()


class LinkdingError(RuntimeError):
    pass


class Client:
    def __init__(self, base_url: Optional[str] = None, token: Optional[str] = None):
        self.base = (
            base_url
            or os.environ.get("LINKDING_URL_INTERNAL")
            or os.environ.get("LINKDING_URL")
            or DEFAULT_BASE
        ).rstrip("/")
        self.token = token or os.environ.get("LINKDING_TOKEN")
        if not self.token:
            raise LinkdingError(
                "LINKDING_TOKEN is not set. A Linkding REST API token is required."
            )

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
    ) -> Any:
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", "Token " + self.token)
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", USER_AGENT)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:400].decode("utf-8", "replace")
            raise LinkdingError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise LinkdingError(f"{method} {url} failed: {exc.reason}") from exc

    def fetch_all_bookmarks(self, query: str = "") -> List[dict]:
        """Fetch all bookmarks matching query, paginating through all results."""
        bookmarks = []
        limit = 100
        offset = 0
        params: Dict[str, Any] = {"limit": limit}
        if query:
            params["q"] = query

        while True:
            params["offset"] = offset
            payload = self._request("GET", "/api/bookmarks/", params)
            if not payload:
                break
            results = payload.get("results") or []
            bookmarks.extend(results)
            if not payload.get("next") or not results:
                break
            offset += limit
        return bookmarks

    def check(self, url: str) -> Optional[dict]:
        """Return the existing bookmark for a URL, or None.

        Uses exact URL search (`/api/bookmarks/?q=...`) rather than `/api/bookmarks/check/`
        because `check/` triggers live HTTP metadata scraping on unbookmarked URLs,
        which times out or fails on private/rate-limited endpoints.
        """
        payload = self._request("GET", "/api/bookmarks/", {"q": url, "limit": 5})
        if not payload:
            return None
        results = payload.get("results") or []
        for b in results:
            if b.get("url", "").rstrip("/").lower() == url.rstrip("/").lower():
                return b
        return None

    def create(
        self,
        url: str,
        title: str,
        tags: List[str],
        description: str = "",
        notes: str = "",
        date_added: Optional[str] = None,
        shared: bool = False,
        unread: bool = False,
    ) -> dict:
        """Create a bookmark, optionally backdated and described.

        Linkding's API accepts `date_added` on create and persists it verbatim.
        """
        body: Dict[str, Any] = {
            "url": url,
            "title": title,
            "tag_names": tags,
            "shared": shared,
            "unread": unread,
        }
        if description:
            body["description"] = description
        if notes:
            body["notes"] = notes
        if date_added:
            body["date_added"] = date_added
        return self._request(
            "POST",
            "/api/bookmarks/",
            params={"disable_scraping": "true"},
            body=body,
        )

    def patch(self, bookmark_id: int, **fields) -> dict:
        """Patch an existing bookmark (e.g. tag_names, description, notes)."""
        return self._request("PATCH", f"/api/bookmarks/{bookmark_id}/", body=fields)

    def count_with_tag(self, tag: str) -> int:
        """Return count of bookmarks currently carrying a tag."""
        q = f"#{tag}"
        payload = self._request("GET", "/api/bookmarks/", {"q": q, "limit": 1})
        return payload.get("count", 0) if payload else 0
