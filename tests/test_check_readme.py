"""Offline unit tests for scripts/check_readme.py (zero network calls)."""

from __future__ import annotations

import email.message
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from typing import Self

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_readme


class FakeResponse:
    def __init__(self, status: int = 200, body: bytes = b"") -> None:
        self.status = status
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def make_http_error(
    url: str,
    code: int,
    body: bytes = b"",
    headers: dict[str, str] | None = None,
) -> urllib.error.HTTPError:
    hdrs = email.message.Message()
    for key, value in (headers or {}).items():
        hdrs[key] = value
    return urllib.error.HTTPError(url, code, f"HTTP {code}", hdrs, io.BytesIO(body))


class TestOfflineHygiene(unittest.TestCase):
    def test_em_and_en_dashes_rejected(self) -> None:
        sample = "Clean line\nBad em dash \u2014 here\nBad en dash \u2013 here\n"
        errors = check_readme.check_dashes(sample)
        self.assertEqual(len(errors), 2)
        self.assertIn("Line 2", errors[0])
        self.assertIn("em dash", errors[0])
        self.assertIn("Line 3", errors[1])
        self.assertIn("en dash", errors[1])

    def test_clean_ascii_hyphens_allowed(self) -> None:
        sample = "Systems engineer -- Rust, C++20, and zero-dep tools.\n"
        self.assertEqual(check_readme.check_dashes(sample), [])

    def test_shields_badges_rejected(self) -> None:
        sample = (
            "![build](https://img.shields.io/github/actions/workflow/status/a/b/ci.yml)\n"
            "![upper](https://IMG.SHIELDS.IO/badge/test-ok-green)\n"
        )
        errors = check_readme.check_no_shields_badges(sample)
        self.assertEqual(len(errors), 2)
        self.assertIn("img.shields.io", errors[0])
        self.assertIn("Line 2", errors[1])

    def test_valid_markdown_table_passes(self) -> None:
        sample = (
            "| Repo | Stack | Notes |\n"
            "| --- | --- | --- |\n"
            "| [oa](https://github.com/alexander-src/oa) | Rust | Handles `a | b` pipes |\n"
            "| [convto](https://github.com/alexander-src/convto) | Rust | Escaped \\| pipe |\n"
        )
        self.assertEqual(check_readme.check_markdown_tables(sample), [])

    def test_markdown_table_column_mismatch_detected(self) -> None:
        sample = (
            "| Col A | Col B | Col C |\n"
            "| --- | --- |\n"
            "| 1 | 2 | 3 |\n"
            "| 1 | 2 |\n"
            "| 1 | 2 | 3 | 4 |\n"
        )
        errors = check_readme.check_markdown_tables(sample)
        self.assertEqual(len(errors), 3)
        self.assertIn("Line 2: table separator has 2 columns, expected 3", errors[0])
        self.assertIn("Line 4: table row has 2 columns, expected 3", errors[1])
        self.assertIn("Line 5: table row has 4 columns, expected 3", errors[2])

    def test_table_inside_code_fence_ignored(self) -> None:
        sample = (
            "```markdown\n"
            "| A | B |\n"
            "| --- | --- |\n"
            "| broken |\n"
            "```\n"
        )
        self.assertEqual(check_readme.check_markdown_tables(sample), [])

    def test_duplicate_links_in_same_section_detected(self) -> None:
        sample = (
            "#### Projects\n"
            "- [oa](https://github.com/alexander-src/oa)\n"
            "- [oa again](https://github.com/alexander-src/oa)\n"
            "#### Other\n"
            "- [oa reference](https://github.com/alexander-src/oa)\n"
        )
        errors = check_readme.check_markdown_links(sample)
        self.assertEqual(len(errors), 1)
        self.assertIn("Line 3: duplicate Markdown link", errors[0])
        self.assertIn("Projects", errors[0])

    def test_malformed_empty_links_detected(self) -> None:
        sample = (
            "- [missing url]()\n"
            "- [](https://example.com)\n"
            "- [blank target](   )\n"
        )
        errors = check_readme.check_markdown_links(sample)
        self.assertEqual(len(errors), 3)
        self.assertTrue(all("malformed empty Markdown link" in e for e in errors))

    def test_real_readme_passes_offline_checks(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertEqual(check_readme.run_offline_checks(readme), [])


class TestReleaseExtractionAndSync(unittest.TestCase):
    def test_extract_repo_releases(self) -> None:
        sample = (
            "| [oa](https://github.com/alexander-src/oa) (`v0.10.0`) | Rust | Scope |\n"
            "| [isa-audit](https://github.com/alexander-src/isa-audit) (`v0.4.0-rc1`) | Rust | Scope |\n"
            "| [homebrew-tap](https://github.com/alexander-src/homebrew-tap) | Ruby | Unversioned |\n"
            "| `sharkdp/bat` | [#4154](https://github.com/sharkdp/bat/pull/4154) | Merged (`v0.26.0`) |\n"
        )
        refs = check_readme.extract_repo_releases(sample)
        self.assertEqual(
            [(r.owner, r.repo, r.version, r.line_no) for r in refs],
            [
                ("alexander-src", "oa", "v0.10.0", 1),
                ("alexander-src", "isa-audit", "v0.4.0-rc1", 2),
            ],
        )

    def test_release_sync_detects_drift_and_uses_github_token(self) -> None:
        sample = (
            "| [oa](https://github.com/alexander-src/oa) (`v0.10.0`) | Rust | ok |\n"
            "| [convto](https://github.com/alexander-src/convto) (`v0.2.0`) | Rust | stale |\n"
        )
        seen_auth: list[str | None] = []

        def fake_opener(req: object, timeout: float = 20.0) -> FakeResponse:
            seen_auth.append(req.get_header("Authorization"))  # type: ignore[attr-defined]
            url = req.full_url  # type: ignore[attr-defined]
            if "/oa/" in url:
                payload = json.dumps({"tag_name": "v0.10.0"}).encode("utf-8")
            else:
                payload = json.dumps({"tag_name": "v0.2.1"}).encode("utf-8")
            return FakeResponse(200, payload)

        errors = check_readme.check_release_sync(
            sample,
            github_token="test-token-123",
            opener=fake_opener,
            sleep_fn=lambda _: None,
        )
        self.assertEqual(seen_auth, ["Bearer test-token-123", "Bearer test-token-123"])
        self.assertEqual(len(errors), 1)
        self.assertIn("release drift for alexander-src/convto", errors[0])
        self.assertIn("README lists v0.2.0, latest GitHub release is v0.2.1", errors[0])


class TestFeedCoverage(unittest.TestCase):
    SAMPLE_ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Technical Write-Ups</title>
  <entry>
    <title>Post One</title>
    <link href="https://alexander-src.github.io/case-studies/one.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Post Two</title>
    <link href="https://alexander-src.github.io/case-studies/two.html" rel="alternate"/>
  </entry>
</feed>
"""

    def test_feed_coverage_passes_when_all_entries_present(self) -> None:
        readme = (
            "#### Technical Write-Ups\n\n"
            "- [Post One](https://alexander-src.github.io/case-studies/one.html)\n"
            "- [Post Two](https://alexander-src.github.io/case-studies/two.html)\n"
        )
        errors = check_readme.check_feed_coverage(
            readme,
            opener=lambda req, timeout=20.0: FakeResponse(200, self.SAMPLE_ATOM),
            sleep_fn=lambda _: None,
        )
        self.assertEqual(errors, [])

    def test_feed_coverage_flags_missing_entry(self) -> None:
        readme = (
            "#### Technical Write-Ups\n\n"
            "- [Post One](https://alexander-src.github.io/case-studies/one.html)\n"
        )
        errors = check_readme.check_feed_coverage(
            readme,
            opener=lambda req, timeout=20.0: FakeResponse(200, self.SAMPLE_ATOM),
            sleep_fn=lambda _: None,
        )
        self.assertEqual(len(errors), 1)
        self.assertIn("case-studies/two.html", errors[0])
        self.assertIn("Post Two", errors[0])

    def test_feed_coverage_handles_unavailable_feed_gracefully(self) -> None:
        readme = "#### Technical Write-Ups\n"

        def fail_opener(req: object, timeout: float = 20.0) -> FakeResponse:
            raise urllib.error.URLError("temporary dns outage")

        errors = check_readme.check_feed_coverage(
            readme,
            max_retries=1,
            opener=fail_opener,
            sleep_fn=lambda _: None,
        )
        self.assertEqual(errors, [])


class TestRetryAndBackoff(unittest.TestCase):
    def test_retries_transient_429_and_503_with_exponential_backoff(self) -> None:
        url = "https://example.com/resource"
        outcomes = [
            make_http_error(url, 429, headers={"Retry-After": "2.5"}),
            make_http_error(url, 503),
            FakeResponse(200, b"ok"),
        ]
        sleeps: list[float] = []

        def fake_opener(req: object, timeout: float = 20.0) -> FakeResponse:
            result = outcomes.pop(0)
            if isinstance(result, Exception):
                raise result
            return result

        status, body = check_readme.fetch_with_retry(
            url,
            max_retries=3,
            base_backoff=1.0,
            opener=fake_opener,
            sleep_fn=sleeps.append,
        )
        self.assertEqual(status, 200)
        self.assertEqual(body, b"ok")
        self.assertEqual(sleeps, [2.5, 2.0])

    def test_retries_network_error_then_succeeds(self) -> None:
        url = "https://example.com/flaky"
        attempts = {"count": 0}
        sleeps: list[float] = []

        def fake_opener(req: object, timeout: float = 20.0) -> FakeResponse:
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise urllib.error.URLError("connection reset")
            return FakeResponse(200, b"recovered")

        status, body = check_readme.fetch_with_retry(
            url,
            max_retries=3,
            base_backoff=0.5,
            opener=fake_opener,
            sleep_fn=sleeps.append,
        )
        self.assertEqual(status, 200)
        self.assertEqual(body, b"recovered")
        self.assertEqual(sleeps, [0.5, 1.0])

    def test_non_retryable_404_does_not_sleep(self) -> None:
        url = "https://example.com/missing"
        sleeps: list[float] = []

        def fake_opener(req: object, timeout: float = 20.0) -> FakeResponse:
            raise make_http_error(url, 404)

        status, _ = check_readme.fetch_with_retry(
            url,
            max_retries=3,
            base_backoff=1.0,
            opener=fake_opener,
            sleep_fn=sleeps.append,
        )
        self.assertEqual(status, 404)
        self.assertEqual(sleeps, [])

    def test_check_single_link_falls_back_from_head_405_to_get(self) -> None:
        url = "https://example.com/get-only"
        methods: list[str] = []

        def fake_opener(req: object, timeout: float = 20.0) -> FakeResponse:
            method = req.get_method()  # type: ignore[attr-defined]
            methods.append(method)
            if method == "HEAD":
                raise make_http_error(url, 405)
            return FakeResponse(200, b"html")

        ok, status, err = check_readme.check_single_link(
            url,
            opener=fake_opener,
            sleep_fn=lambda _: None,
        )
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertEqual(err, "")
        self.assertEqual(methods, ["HEAD", "GET"])


if __name__ == "__main__":
    unittest.main()
