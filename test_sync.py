"""Unit tests for GitHub stars sync logic."""

import os
import tempfile
import unittest
from emit import parse_timestamp, write_netscape_html
from tagging import merge_tags, normalize_tag, tags_for_repo


class TestTagging(unittest.TestCase):
    def test_normalize_tag(self):
        self.assertEqual(normalize_tag("Python"), "python")
        self.assertEqual(normalize_tag("Machine Learning"), "machine-learning")
        self.assertEqual(normalize_tag("C++"), "c++")
        self.assertEqual(normalize_tag("foo_bar_baz"), "foo-bar-baz")
        self.assertEqual(normalize_tag("  --trailing-space-- "), "trailing-space")
        self.assertEqual(normalize_tag(""), "")

    def test_tags_for_repo(self):
        repo = {
            "name": "decafclaw",
            "full_name": "lmorchard/decafclaw",
            "language": "Python",
            "topics": ["ai-agent", "homelab", "python"],
        }
        tags = tags_for_repo(repo)
        self.assertEqual(
            tags,
            ["ai-agent", "github", "github-star", "homelab", "python"],
        )

    def test_merge_tags_additive_only(self):
        existing = ["hand-tagged", "read-later", "github"]
        desired = ["github", "github-star", "python"]
        final, added, already = merge_tags(existing, desired)

        # Ensure hand-tagged and read-later are NOT dropped
        self.assertIn("hand-tagged", final)
        self.assertIn("read-later", final)
        self.assertEqual(added, ["github-star", "python"])
        self.assertEqual(already, ["github"])
        self.assertEqual(
            final, ["github", "github-star", "hand-tagged", "python", "read-later"]
        )

    def test_parse_timestamp(self):
        ts = "2023-04-12T14:32:00Z"
        epoch = parse_timestamp(ts)
        self.assertEqual(epoch, 1681309920)

    def test_write_netscape_html(self):
        items = [
            {
                "url": "https://github.com/foo/bar",
                "title": "foo/bar",
                "tags": ["github", "github-star", "python"],
                "starred_at": "2023-04-12T14:32:00Z",
                "description": "A cool repo",
            }
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            out = os.path.join(tmpdir, "import.html")
            res = write_netscape_html(out, items)
            self.assertEqual(res["emitted"], 1)
            with open(out, encoding="utf-8") as f:
                content = f.read()
            self.assertIn('HREF="https://github.com/foo/bar"', content)
            self.assertIn('ADD_DATE="1681309920"', content)
            self.assertIn('TAGS="github,github-star,python"', content)
            self.assertIn("<DD>A cool repo", content)


if __name__ == "__main__":
    unittest.main()

