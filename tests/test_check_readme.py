"""Offline unit tests for scripts/check_readme.py (zero network calls)."""

from __future__ import annotations

import email.message
import io
import json
import sys
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path
from typing import Self
from unittest import mock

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


class TestTapSync(unittest.TestCase):
    def test_extract_tap_formulas_from_readme_snippet(self) -> None:
        sample = (
            "| [homebrew-tap](https://github.com/alexander-src/homebrew-tap) | Ruby | "
            "Homebrew formulas (`oa`, `bincompat`, `convto`, `isa-audit`) |\n"
        )
        self.assertEqual(
            check_readme.extract_tap_formulas(sample),
            ["oa", "bincompat", "convto", "isa-audit"],
        )

    def test_parse_formula_version(self) -> None:
        self.assertEqual(
            check_readme.parse_formula_version('class Oa < Formula\n  version "0.11.0"\nend\n'),
            "v0.11.0",
        )
        self.assertEqual(
            check_readme.parse_formula_version('  version "v0.3.0"\n'),
            "v0.3.0",
        )
        self.assertIsNone(check_readme.parse_formula_version("class Empty < Formula\nend\n"))

    def test_check_tap_sync_passes_and_records_results(self) -> None:
        sample = (
            "| [oa](https://github.com/alexander-src/oa) (`v0.11.0`) | Rust | ok |\n"
            "| [bincompat](https://github.com/alexander-src/bincompat) (`v0.3.0`) | Rust | ok |\n"
            "| [homebrew-tap](https://github.com/alexander-src/homebrew-tap) | Ruby | "
            "Verified Homebrew formulas (`oa`, `bincompat`) with CI. |\n"
        )
        formulas_rb = {
            "oa.rb": b'class Oa < Formula\n  version "0.11.0"\nend\n',
            "bincompat.rb": b'class Bincompat < Formula\n  version "0.3.0"\nend\n',
        }
        seen_urls: list[str] = []

        def fake_opener(req: object, timeout: float = 20.0) -> FakeResponse:
            url = req.full_url  # type: ignore[attr-defined]
            seen_urls.append(url)
            for filename, body in formulas_rb.items():
                if url.endswith(f"/Formula/{filename}"):
                    return FakeResponse(200, body)
            raise AssertionError(f"Unexpected URL: {url}")

        records: list[dict[str, object]] = []
        errors = check_readme.check_tap_sync(
            sample,
            quiet=True,
            records=records,
            opener=fake_opener,
            sleep_fn=lambda _: None,
        )
        self.assertEqual(errors, [])
        self.assertEqual(len(seen_urls), 2)
        self.assertEqual(
            records,
            [
                {
                    "formula": "oa",
                    "readme_version": "v0.11.0",
                    "tap_version": "v0.11.0",
                    "ok": True,
                },
                {
                    "formula": "bincompat",
                    "readme_version": "v0.3.0",
                    "tap_version": "v0.3.0",
                    "ok": True,
                },
            ],
        )

    def test_check_tap_sync_detects_drift_missing_formula_and_unversioned_ref(self) -> None:
        sample = (
            "| [oa](https://github.com/alexander-src/oa) (`v0.11.0`) | Rust | ok |\n"
            "| [convto](https://github.com/alexander-src/convto) (`v0.3.0`) | Rust | ok |\n"
            "| [homebrew-tap](https://github.com/alexander-src/homebrew-tap) | Ruby | "
            "Verified Homebrew formulas (`oa`, `convto`, `ghost`) with CI. |\n"
        )

        def fake_opener(req: object, timeout: float = 20.0) -> FakeResponse:
            url = req.full_url  # type: ignore[attr-defined]
            if url.endswith("/Formula/oa.rb"):
                return FakeResponse(200, b'class Oa < Formula\n  version "0.10.0"\nend\n')
            if url.endswith("/Formula/convto.rb"):
                raise make_http_error(url, 404)
            raise AssertionError(f"Unexpected URL: {url}")

        records: list[dict[str, object]] = []
        errors = check_readme.check_tap_sync(
            sample,
            quiet=True,
            records=records,
            opener=fake_opener,
            sleep_fn=lambda _: None,
        )
        self.assertEqual(len(errors), 3)
        self.assertIn("homebrew-tap drift for oa", errors[0])
        self.assertIn("README lists v0.11.0", errors[0])
        self.assertIn("declares v0.10.0", errors[0])
        self.assertIn("HTTP 404 fetching alexander-src/homebrew-tap Formula/convto.rb", errors[1])
        self.assertIn("Homebrew tap formula 'ghost' has no versioned", errors[2])
        self.assertEqual(len(records), 3)
        self.assertTrue(all(not r["ok"] for r in records))


class TestFeedAlignmentAndJsonMode(unittest.TestCase):
    TEN_ENTRY_FEED = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Alexander: Technical Write-Ups</title>
  <entry>
    <title>Zero-dependency JSON Schema validation, streaming profile diffs, and 4.6x cached ELF closures</title>
    <link href="https://alexander-src.github.io/case-studies/zero-dep-schema-and-streaming-perf.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Single-pass compatibility matrices, linker quirks, and 642x profiling wins</title>
    <link href="https://alexander-src.github.io/case-studies/single-pass-matrices-and-real-world-perf.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Nine formats, binary header probes, and a 62x serializer rewrite in safe Rust</title>
    <link href="https://alexander-src.github.io/case-studies/convto-zero-dep-format-engine.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Extending a zero-dependency ISA auditor to 3 OS formats and 3 CPU architectures</title>
    <link href="https://alexander-src.github.io/case-studies/multi-os-multi-arch-isa-audit.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Dogfooding oa on three zero-dependency Rust tools</title>
    <link href="https://alexander-src.github.io/case-studies/dogfooding-oa-three-rust-tools.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Static ELF64 ABI and hardening gating in zero-dependency Rust</title>
    <link href="https://alexander-src.github.io/case-studies/bincompat-elf-abi-gate.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Hybrid desktop automation without stealing the mouse</title>
    <link href="https://alexander-src.github.io/case-studies/computer-use-architecture.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Why coding agents fake benchmarks, and the Rust guardrail I built to stop them</title>
    <link href="https://alexander-src.github.io/case-studies/guardrails-for-agent-benchmarks.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Profile-guided CPU and peak RSS optimization in real codebases</title>
    <link href="https://alexander-src.github.io/case-studies/perf-and-memory.html" rel="alternate"/>
  </entry>
  <entry>
    <title>Two real x86-64 and ELF bugs that synthetic unit tests missed</title>
    <link href="https://alexander-src.github.io/case-studies/isa-audit.html" rel="alternate"/>
  </entry>
</feed>
"""

    def test_real_readme_selected_writing_are_valid_feed_entries_and_within_budget(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        feed_urls = {
            e.url.rstrip("/")
            for e in check_readme.parse_feed_entries(self.TEN_ENTRY_FEED)
        }
        selected = [
            url.rstrip("/")
            for url in check_readme.extract_section_urls(readme, "Selected Writing")
        ]
        self.assertGreaterEqual(len(selected), 3)
        self.assertLessEqual(len(selected), 5)
        for url in selected:
            self.assertIn(url, feed_urls)
        self.assertEqual(check_readme.check_max_words(readme, 300), [])

    def test_cli_json_mode_offline_pass_and_fail(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            rc = check_readme.main(["--readme", str(ROOT / "README.md"), "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(out.getvalue())
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["error_count"], 0)
        self.assertEqual(payload["errors"], [])
        self.assertTrue(payload["checks"]["offline"]["ok"])
        self.assertNotIn("links", payload["checks"])

        with tempfile.TemporaryDirectory() as tmp:
            bad_path = Path(tmp) / "README.md"
            bad_path.write_text("Bad em dash \u2014 here\n", encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                rc = check_readme.main(["--readme", str(bad_path), "--json"])
            self.assertEqual(rc, 1)
            payload = json.loads(out.getvalue())
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error_count"], 1)
            self.assertIn("em dash", payload["errors"][0])

    def test_cli_json_mode_with_all_network_checks_mocked(self) -> None:
        sample = (
            "| Repository | Stack | Scope |\n"
            "| --- | --- | --- |\n"
            "| [oa](https://github.com/alexander-src/oa) (`v0.11.0`) | Rust | Tool |\n"
            "| [homebrew-tap](https://github.com/alexander-src/homebrew-tap) | Ruby | "
            "Verified Homebrew formulas (`oa`) with CI. |\n\n"
            "#### Technical Write-Ups\n\n"
            "- [Static ELF64 ABI and Hardening Gating in Zero-Dependency Rust (`bincompat`)]"
            "(https://alexander-src.github.io/case-studies/bincompat-elf-abi-gate.html)\n"
        )
        one_entry_feed = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>Static ELF64 ABI and hardening gating in zero-dependency Rust</title>
    <link href="https://alexander-src.github.io/case-studies/bincompat-elf-abi-gate.html" rel="alternate"/>
  </entry>
</feed>
"""
        one_entry_sitemap = b"""<?xml version="1.0" encoding="utf-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://alexander-src.github.io/case-studies/bincompat-elf-abi-gate.html</loc>
  </url>
</urlset>
"""

        def fake_urlopen(req: object, timeout: float = 20.0) -> FakeResponse:
            url = req.full_url  # type: ignore[attr-defined]
            if url == "https://api.github.com/repos/alexander-src/oa/releases/latest":
                return FakeResponse(200, json.dumps({"tag_name": "v0.11.0"}).encode())
            if url.endswith("/Formula/oa.rb"):
                return FakeResponse(200, b'class Oa < Formula\n  version "0.11.0"\nend\n')
            if url == check_readme.DEFAULT_FEED_URL:
                return FakeResponse(200, one_entry_feed)
            if url == check_readme.DEFAULT_SITEMAP_URL:
                return FakeResponse(200, one_entry_sitemap)
            return FakeResponse(200, b"ok")

        with tempfile.TemporaryDirectory() as tmp:
            readme_path = Path(tmp) / "README.md"
            readme_path.write_text(sample, encoding="utf-8")
            out = io.StringIO()
            with (
                mock.patch("urllib.request.urlopen", side_effect=fake_urlopen),
                redirect_stdout(out),
            ):
                rc = check_readme.main(
                    [
                        "--readme",
                        str(readme_path),
                        "--check-links",
                        "--check-releases",
                        "--check-tap",
                        "--check-sitemap",
                        "--workers",
                        "1",
                        "--json",
                    ]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["checks"]["links"]["checked"], 3)
            self.assertEqual(payload["checks"]["releases"]["checked"], 1)
            self.assertEqual(payload["checks"]["feed"]["checked"], 1)
            self.assertEqual(payload["checks"]["tap"]["checked"], 1)
            self.assertEqual(payload["checks"]["tap"]["results"][0]["tap_version"], "v0.11.0")
            self.assertTrue(payload["checks"]["sitemap"]["ok"])
            self.assertEqual(payload["checks"]["sitemap"]["checked"], 2)


class TestHygieneExtensions(unittest.TestCase):
    def test_trailing_whitespace_rejected_outside_code_fences(self) -> None:
        sample = (
            "Clean line\n"
            "Line with trailing spaces   \n"
            "Line with trailing tab\t\n"
            "```text\n"
            "Inside code fence trailing spaces   \n"
            "```\n"
        )
        errors = check_readme.check_trailing_whitespace(sample)
        self.assertEqual(len(errors), 2)
        self.assertIn("Line 2: stray trailing whitespace", errors[0])
        self.assertIn("Line 3: stray trailing whitespace", errors[1])

    def test_anchor_and_relative_links_and_duplicate_normalization(self) -> None:
        sample = (
            "### Alexander (`alexander-src`)\n\n"
            "Site: [home](https://alexander-src.github.io) · [Jump](#technical-write-ups)\n\n"
            "#### Projects\n\n"
            "- [home again](https://alexander-src.github.io/) (allowed in a new section)\n"
            "- [dup trailing slash](https://alexander-src.github.io)\n"
            "- [bad anchor](#does-not-exist)\n"
            "- [empty anchor](#)\n"
            "- [missing local](docs/missing.md)\n\n"
            "#### Technical Write-Ups\n\n"
            "- [Post](https://alexander-src.github.io/case-studies/one.html)\n"
        )
        errors = check_readme.check_markdown_links(sample)
        self.assertEqual(len(errors), 4)
        self.assertIn("Line 8: duplicate Markdown link", errors[0])
        self.assertIn("Line 9: broken Markdown anchor link '#does-not-exist'", errors[1])
        self.assertIn("Line 10: broken Markdown anchor link '#'", errors[2])
        self.assertIn("Line 11: broken relative Markdown link 'docs/missing.md'", errors[3])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notes.md").write_text("hi\n", encoding="utf-8")
            ok_rel = "#### Docs\n\n- [Notes](notes.md)\n- [Back](#docs)\n"
            self.assertEqual(check_readme.check_markdown_links(ok_rel, base_dir=root), [])


class TestSitemapAlignment(unittest.TestCase):
    FULL_SITEMAP = b"""<?xml version="1.0" encoding="utf-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://alexander-src.github.io/</loc></url>
  <url><loc>https://alexander-src.github.io/cv.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/zero-dep-schema-and-streaming-perf.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/single-pass-matrices-and-real-world-perf.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/convto-zero-dep-format-engine.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/multi-os-multi-arch-isa-audit.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/dogfooding-oa-three-rust-tools.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/bincompat-elf-abi-gate.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/computer-use-architecture.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/guardrails-for-agent-benchmarks.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/perf-and-memory.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/isa-audit.html</loc></url>
</urlset>
"""

    def test_parse_sitemap_urls_and_invalid_root(self) -> None:
        urls = check_readme.parse_sitemap_urls(self.FULL_SITEMAP)
        self.assertEqual(len(urls), 12)
        self.assertEqual(urls[0], "https://alexander-src.github.io/")
        with self.assertRaises(ET.ParseError):
            check_readme.parse_sitemap_urls(b"<feed/>")

    def test_real_readme_aligns_with_curated_sitemap_and_ignores_non_html_assets(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        with_feed_link = (
            readme
            + "\n- [Atom feed](https://alexander-src.github.io/feed.xml)\n"
            + "- [Logo](https://alexander-src.github.io/assets/logo.png)\n"
        )
        records: list[dict[str, object]] = []
        errors = check_readme.check_sitemap_alignment(
            with_feed_link,
            require_all_case_studies=False,
            quiet=True,
            records=records,
            opener=lambda req, timeout=20.0: FakeResponse(200, self.FULL_SITEMAP),
            sleep_fn=lambda _: None,
        )
        self.assertEqual(errors, [])
        # Website root + cv.html + 4 curated case studies -> 6 HTML pages checked against sitemap.
        self.assertEqual(len(records), 6)
        self.assertTrue(all(r["ok"] is True for r in records))

    def test_sitemap_detects_missing_case_study_and_unlisted_readme_page(self) -> None:
        sample = (
            "Site: [home](https://alexander-src.github.io) · "
            "[Ghost](https://alexander-src.github.io/unlisted.html)\n\n"
            "#### Technical Write-Ups\n\n"
            "- [One](https://alexander-src.github.io/case-studies/one.html)\n"
        )
        sitemap = b"""<?xml version="1.0" encoding="utf-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://alexander-src.github.io/</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/one.html</loc></url>
  <url><loc>https://alexander-src.github.io/case-studies/forgotten.html</loc></url>
</urlset>
"""
        records: list[dict[str, object]] = []
        errors = check_readme.check_sitemap_alignment(
            sample,
            quiet=True,
            records=records,
            opener=lambda req, timeout=20.0: FakeResponse(200, sitemap),
            sleep_fn=lambda _: None,
        )
        self.assertEqual(len(errors), 2)
        self.assertIn("unlisted.html", errors[0])
        self.assertIn("missing from", errors[0])
        self.assertIn("forgotten.html", errors[1])
        self.assertIn("Sitemap case study missing", errors[1])

    def test_sitemap_reports_http_network_xml_and_empty_errors(self) -> None:
        sample = "Site: [home](https://alexander-src.github.io)\n"

        err_404 = check_readme.check_sitemap_alignment(
            sample,
            quiet=True,
            opener=lambda req, timeout=20.0: FakeResponse(404, b""),
            sleep_fn=lambda _: None,
        )
        self.assertIn("returned HTTP 404", err_404[0])

        def fail_net(req: object, timeout: float = 20.0) -> FakeResponse:
            raise urllib.error.URLError("dns error")

        err_net = check_readme.check_sitemap_alignment(
            sample,
            max_retries=0,
            quiet=True,
            opener=fail_net,
            sleep_fn=lambda _: None,
        )
        self.assertIn("Failed to fetch sitemap", err_net[0])

        err_xml = check_readme.check_sitemap_alignment(
            sample,
            quiet=True,
            opener=lambda req, timeout=20.0: FakeResponse(200, b"<not-valid"),
            sleep_fn=lambda _: None,
        )
        self.assertIn("Invalid XML in sitemap", err_xml[0])

        err_empty = check_readme.check_sitemap_alignment(
            sample,
            quiet=True,
            opener=lambda req, timeout=20.0: FakeResponse(
                200, b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"/>'
            ),
            sleep_fn=lambda _: None,
        )
        self.assertIn("contains no <loc> URLs", err_empty[0])

    def test_curated_sitemap_and_max_words_guard(self) -> None:
        sitemap = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            b"<url><loc>https://alexander-src.github.io/</loc></url>"
            b"<url><loc>https://alexander-src.github.io/case-studies/a.html</loc></url>"
            b"<url><loc>https://alexander-src.github.io/case-studies/b.html</loc></url>"
            b"</urlset>"
        )
        curated_md = (
            "### Alexander\n\n"
            "[Site](https://alexander-src.github.io)\n"
            "- [Post A](https://alexander-src.github.io/case-studies/a.html)\n"
        )
        errs = check_readme.check_sitemap_alignment(
            curated_md,
            require_all_case_studies=False,
            quiet=True,
            opener=lambda req, timeout=20.0: FakeResponse(200, sitemap),
            sleep_fn=lambda _: None,
        )
        self.assertEqual(errs, [])

        bad_md = "[Missing](https://alexander-src.github.io/case-studies/missing.html)\n"
        errs_missing = check_readme.check_sitemap_alignment(
            bad_md,
            require_all_case_studies=False,
            quiet=True,
            opener=lambda req, timeout=20.0: FakeResponse(200, sitemap),
            sleep_fn=lambda _: None,
        )
        self.assertEqual(len(errs_missing), 1)
        self.assertIn("missing from", errs_missing[0])

        self.assertEqual(check_readme.check_max_words(curated_md, 10), [])
        over = check_readme.check_max_words(curated_md, 2)
        self.assertEqual(len(over), 1)
        self.assertIn("exceeding --max-words 2", over[0])


if __name__ == "__main__":
    unittest.main()
