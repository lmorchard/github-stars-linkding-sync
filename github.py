"""GitHub API client for fetching starred repositories with starred_at timestamps."""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, Generator, List, Optional, Tuple

GITHUB_API_BASE = "https://api.github.com"
USER_AGENT = "github-stars-linkding-sync/0.1"
TIMEOUT = 30


class GithubError(RuntimeError):
    pass


class Client:
    def __init__(self, token: Optional[str] = None, base_url: Optional[str] = None):
        self.base = (base_url or os.environ.get("GITHUB_API_BASE") or GITHUB_API_BASE).rstrip("/")
        self.token = token or os.environ.get("GITHUB_TOKEN")
        if not self.token:
            raise GithubError(
                "GITHUB_TOKEN is not set. A personal access token with starring:read is required."
            )

    def _request(self, method: str, path: str, params: Optional[Dict] = None) -> Tuple[dict, dict]:
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)

        req = urllib.request.Request(url, method=method)
        req.add_header("Authorization", f"Bearer {self.token}")
        # Crucial header: returns { starred_at: "...", repo: { ... } }
        req.add_header("Accept", "application/vnd.github.star+json")
        req.add_header("User-Agent", USER_AGENT)
        req.add_header("X-GitHub-Api-Version", "2022-11-28")

        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                headers = dict(resp.info())
                raw = resp.read()
                return (json.loads(raw) if raw else None), headers
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:400].decode("utf-8", "replace")
            raise GithubError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise GithubError(f"{method} {url} failed: {exc.reason}") from exc

    def fetch_starred_repos(
        self,
        max_pages: Optional[int] = None,
        per_page: int = 100,
        stop_url: Optional[str] = None,
    ) -> Generator[dict, None, None]:
        """Fetch starred repositories with starred_at timestamps, newest first.

        If stop_url is provided, pagination terminates when encountering that URL.
        """
        page = 1
        while True:
            if max_pages and page > max_pages:
                break

            params = {"per_page": per_page, "page": page}
            payload, headers = self._request("GET", "/user/starred", params=params)

            if not payload or not isinstance(payload, list):
                break

            for item in payload:
                # When Accept: application/vnd.github.star+json is sent, payload is a list of
                # { "starred_at": "...", "repo": { ... } }
                starred_at = item.get("starred_at")
                repo = item.get("repo", {})
                html_url = repo.get("html_url")

                if not html_url:
                    continue

                if stop_url and html_url.lower() == stop_url.lower():
                    # Reached high-water mark; stop pagination
                    return

                yield {
                    "starred_at": starred_at,
                    "id": repo.get("id"),
                    "name": repo.get("name"),
                    "full_name": repo.get("full_name"),
                    "url": html_url,
                    "description": repo.get("description") or "",
                    "homepage": repo.get("homepage") or "",
                    "language": repo.get("language") or "",
                    "topics": repo.get("topics") or [],
                    "stargazers_count": repo.get("stargazers_count", 0),
                }

            # Check if there's a next page via Link header
            link_header = headers.get("link", "") or headers.get("Link", "")
            if 'rel="next"' not in link_header:
                break

            page += 1
            time.sleep(0.2)  # courteous pacing
