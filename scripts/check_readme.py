#!/usr/bin/env python3
"""Verify profile README hygiene, Markdown structure, HTTPS links, and release sync."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

DEFAULT_FEED_URL = "https://alexander-src.github.io/feed.xml"
DEFAULT_SITEMAP_URL = "https://alexander-src.github.io/sitemap.xml"
DEFAULT_OWNER = "alexander-src"
DEFAULT_TAP_REPO = "alexander-src/homebrew-tap"
DEFAULT_TAP_BRANCH = "main"
DEFAULT_USER_AGENT = (
    "alexander-src-readme-check/1.0 (+https://github.com/alexander-src/alexander-src)"
)
RETRYABLE_HTTP_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
NON_HTML_ASSET_SUFFIXES = (
    ".xml",
    ".json",
    ".txt",
    ".css",
    ".js",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".webp",
    ".ico",
    ".pdf",
    ".zip",
    ".gz",
)

FENCE_RE = re.compile(r"^\s*(?P<fence>`{3,}|~{3,})")
HEADING_RE = re.compile(r"^\s*#{1,6}\s+(?P<title>.+?)\s*#*\s*$")
TABLE_SEP_RE = re.compile(
    r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$"
    r"|^\s*\|\s*:?-{3,}:?\s*\|\s*$"
)
MARKDOWN_LINK_RE = re.compile(r"(?<!!)\[(?P<label>[^\]]*)\]\((?P<target>[^)]*)\)")
HTTPS_URL_RE = re.compile(r"https://[^\s\)\]>\"']+")
SHIELDS_RE = re.compile(r"img\.shields\.io", re.IGNORECASE)
TAP_FORMULAS_RE = re.compile(
    r"Homebrew formulas?\s*\((?P<list>[^)]+)\)", re.IGNORECASE
)
BACKTICK_TOKEN_RE = re.compile(r"`([A-Za-z0-9][A-Za-z0-9._-]*)`")
FORMULA_VERSION_RE = re.compile(r'^\s*version\s+"([^"]+)"', re.MULTILINE)


@dataclass(frozen=True)
class RepoReleaseRef:
    owner: str
    repo: str
    version: str
    line_no: int


@dataclass(frozen=True)
class FeedEntry:
    url: str
    title: str


def _iter_non_code_lines(text: str) -> Iterable[tuple[int, str]]:
    """Yield (1-based line_no, line) pairs outside fenced code blocks."""
    in_fence = False
    fence_char = ""
    fence_len = 0

    for line_no, line in enumerate(text.splitlines(), start=1):
        match = FENCE_RE.match(line)
        if match:
            marker = match.group("fence")
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
                fence_char = ""
                fence_len = 0
                continue
        if not in_fence:
            yield line_no, line


def _split_table_cells(line: str) -> list[str]:
    """Split a Markdown pipe-table row into cells, respecting escapes and backticks."""
    stripped = line.strip().removeprefix("|")
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]

    cells: list[str] = []
    current: list[str] = []
    in_code = False
    escaped = False

    for ch in stripped:
        if escaped:
            current.append(ch)
            escaped = False
            continue
        if ch == "\\" and not in_code:
            current.append(ch)
            escaped = True
            continue
        if ch == "`":
            in_code = not in_code
            current.append(ch)
            continue
        if ch == "|" and not in_code:
            cells.append("".join(current).strip())
            current = []
            continue
        current.append(ch)

    cells.append("".join(current).strip())
    return cells


def _is_pipe_row(line: str) -> bool:
    stripped = line.strip()
    if not stripped or "|" not in stripped:
        return False
    # Avoid treating prose lines with an inline code pipe as a table unless
    # there is an unescaped pipe outside backticks.
    return len(_split_table_cells(stripped)) > 1 or (
        stripped.startswith("|") and stripped.endswith("|")
    )


def check_dashes(text: str) -> list[str]:
    """Reject em dashes and en dashes anywhere in the document."""
    errors: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if "\u2014" in line:
            errors.append(f"Line {line_no}: unexpected em dash (\\u2014)")
        if "\u2013" in line:
            errors.append(f"Line {line_no}: unexpected en dash (\\u2013)")
    return errors


def check_no_shields_badges(text: str) -> list[str]:
    """Reject decorative img.shields.io badge URLs."""
    errors: list[str] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if SHIELDS_RE.search(line):
            errors.append(f"Line {line_no}: decorative img.shields.io badge not allowed")
    return errors


def check_markdown_tables(text: str) -> list[str]:
    """Validate that every Markdown table has consistent column counts across all rows."""
    errors: list[str] = []
    lines = list(_iter_non_code_lines(text))
    idx = 0
    total = len(lines)

    while idx < total:
        line_no, line = lines[idx]
        if idx + 1 < total and _is_pipe_row(line):
            sep_line_no, sep_line = lines[idx + 1]
            if TABLE_SEP_RE.match(sep_line):
                expected_cols = len(_split_table_cells(line))
                sep_cols = len(_split_table_cells(sep_line))
                if sep_cols != expected_cols:
                    errors.append(
                        f"Line {sep_line_no}: table separator has {sep_cols} columns, "
                        f"expected {expected_cols} (header at line {line_no})"
                    )
                idx += 2
                while idx < total:
                    row_line_no, row_line = lines[idx]
                    if not row_line.strip() or not _is_pipe_row(row_line):
                        break
                    row_cols = len(_split_table_cells(row_line))
                    if row_cols != expected_cols:
                        errors.append(
                            f"Line {row_line_no}: table row has {row_cols} columns, "
                            f"expected {expected_cols} (header at line {line_no})"
                        )
                    idx += 1
                continue
        idx += 1

    return errors


def check_trailing_whitespace(text: str) -> list[str]:
    """Reject stray trailing spaces or tabs outside fenced code blocks."""
    errors: list[str] = []
    for line_no, line in _iter_non_code_lines(text):
        if line != line.rstrip(" \t"):
            errors.append(f"Line {line_no}: stray trailing whitespace")
    return errors


def _slugify_heading(title: str) -> str:
    """Produce a GitHub-compatible Markdown heading anchor slug."""
    plain = MARKDOWN_LINK_RE.sub(r"\g<label>", title)
    plain = plain.replace("`", "").strip().lower()
    cleaned = re.sub(r"[^\w\s-]", "", plain)
    return re.sub(r"\s+", "-", cleaned)


def extract_heading_anchors(text: str) -> set[str]:
    """Return all valid GitHub-style heading anchor slugs in the document."""
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for _, line in _iter_non_code_lines(text):
        heading = HEADING_RE.match(line)
        if not heading:
            continue
        base = _slugify_heading(heading.group("title"))
        if not base:
            continue
        seen = counts.get(base, 0)
        slug = base if seen == 0 else f"{base}-{seen}"
        counts[base] = seen + 1
        anchors.add(slug)
    return anchors


def check_markdown_links(
    text: str, *, base_dir: Path | None = None
) -> list[str]:
    """Detect empty links, broken anchors/relative paths, and duplicate links per section."""
    errors: list[str] = []
    heading_anchors = extract_heading_anchors(text)
    current_section = "(top)"
    seen_by_section: dict[str, dict[str, int]] = {}

    for line_no, line in _iter_non_code_lines(text):
        heading = HEADING_RE.match(line)
        if heading:
            current_section = heading.group("title").strip()
            continue

        section_seen = seen_by_section.setdefault(current_section, {})
        for match in MARKDOWN_LINK_RE.finditer(line):
            label = match.group("label").strip()
            target = match.group("target").strip()
            if not label or not target:
                errors.append(
                    f"Line {line_no}: malformed empty Markdown link '{match.group(0)}'"
                )
                continue
            # Strip optional Markdown link title: [text](https://example.com "title")
            url = target.split()[0]

            if url.startswith("#"):
                slug = url[1:].strip().lower()
                if not slug or slug not in heading_anchors:
                    errors.append(
                        f"Line {line_no}: broken Markdown anchor link '{url}'"
                    )
                    continue
            elif not url.startswith(("https://", "http://", "mailto:")):
                rel_path = url.split("#", 1)[0].split("?", 1)[0]
                exists = (
                    base_dir is not None
                    and bool(rel_path)
                    and (base_dir / rel_path).exists()
                )
                if not exists:
                    errors.append(
                        f"Line {line_no}: broken relative Markdown link '{url}'"
                    )
                    continue

            dedup_key = (
                url.rstrip("/") if url.startswith(("https://", "http://")) else url
            )
            if dedup_key in section_seen:
                first_line = section_seen[dedup_key]
                errors.append(
                    f"Line {line_no}: duplicate Markdown link '{url}' in section "
                    f"'{current_section}' (first seen on line {first_line})"
                )
            else:
                section_seen[dedup_key] = line_no

    return errors


def extract_https_urls(text: str) -> list[str]:
    """Return sorted unique HTTPS URLs referenced in the README."""
    urls: set[str] = set()
    for _, line in _iter_non_code_lines(text):
        for url in HTTPS_URL_RE.findall(line):
            urls.add(url.rstrip(".,;:"))
    return sorted(urls)


def extract_repo_releases(
    text: str, owner: str = DEFAULT_OWNER
) -> list[RepoReleaseRef]:
    """Extract [name](https://github.com/<owner>/<repo>) (`vX.Y.Z`) references."""
    pattern = re.compile(
        r"\[[^\]]+\]\(https://github\.com/"
        + re.escape(owner)
        + r"/(?P<repo>[A-Za-z0-9_.-]+)\)\s*\(`(?P<version>v[0-9]+(?:\.[0-9]+)+(?:[-+][A-Za-z0-9_.-]+)?)`\)"
    )
    refs: list[RepoReleaseRef] = []
    for line_no, line in _iter_non_code_lines(text):
        for match in pattern.finditer(line):
            refs.append(
                RepoReleaseRef(
                    owner=owner,
                    repo=match.group("repo"),
                    version=match.group("version"),
                    line_no=line_no,
                )
            )
    return refs


def extract_tap_formulas(
    text: str, tap_repo: str = DEFAULT_TAP_REPO
) -> list[str]:
    """Extract formula names listed on the homebrew-tap row in README.md."""
    tap_url = f"https://github.com/{tap_repo}"
    formulas: list[str] = []
    seen: set[str] = set()

    for _, line in _iter_non_code_lines(text):
        if tap_url not in line:
            continue
        match = TAP_FORMULAS_RE.search(line)
        if not match:
            continue
        for name in BACKTICK_TOKEN_RE.findall(match.group("list")):
            if name not in seen:
                seen.add(name)
                formulas.append(name)

    return formulas


def parse_formula_version(formula_text: str) -> str | None:
    """Extract normalized vX.Y.Z version from a Homebrew formula .rb file."""
    match = FORMULA_VERSION_RE.search(formula_text)
    if not match:
        return None
    raw = match.group(1).strip()
    if not raw:
        return None
    return raw if raw.startswith("v") else f"v{raw}"


def extract_section_urls(text: str, section_title: str) -> set[str]:
    """Extract all Markdown link URLs from the named heading section."""
    target_lower = section_title.strip().lower()
    in_section = False
    section_level = 0
    urls: set[str] = set()

    for _, line in _iter_non_code_lines(text):
        heading = HEADING_RE.match(line)
        if heading:
            level = len(line.lstrip()) - len(line.lstrip().lstrip("#"))
            title = heading.group("title").strip().lower()
            if in_section and level <= section_level:
                break
            if title == target_lower:
                in_section = True
                section_level = level
            continue

        if in_section:
            for match in MARKDOWN_LINK_RE.finditer(line):
                target = match.group("target").strip()
                if target:
                    urls.add(target.split()[0])

    return urls


def parse_feed_entries(xml_bytes: bytes) -> list[FeedEntry]:
    """Parse Atom or RSS feed XML and return published entry links and titles."""
    root = ET.fromstring(xml_bytes)
    entries: list[FeedEntry] = []

    def local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    root_tag = local_name(root.tag)
    if root_tag == "feed":
        for elem in root:
            if local_name(elem.tag) != "entry":
                continue
            title = ""
            href = ""
            fallback_id = ""
            for child in elem:
                name = local_name(child.tag)
                if name == "title" and child.text:
                    title = child.text.strip()
                elif name == "link":
                    link_href = (child.attrib.get("href") or "").strip()
                    rel = child.attrib.get("rel", "alternate")
                    if link_href and (rel == "alternate" or not href):
                        href = link_href
                elif name == "id" and child.text:
                    fallback_id = child.text.strip()
            url = href or fallback_id
            if url:
                entries.append(FeedEntry(url=url, title=title))
    elif root_tag == "rss":
        for channel in root:
            if local_name(channel.tag) != "channel":
                continue
            for item in channel:
                if local_name(item.tag) != "item":
                    continue
                title = ""
                url = ""
                for child in item:
                    name = local_name(child.tag)
                    if name == "title" and child.text:
                        title = child.text.strip()
                    elif name == "link" and child.text:
                        url = child.text.strip()
                if url:
                    entries.append(FeedEntry(url=url, title=title))

    return entries


def _retry_delay(
    exc: BaseException, attempt: int, base_backoff: float
) -> float:
    if isinstance(exc, urllib.error.HTTPError) and exc.headers is not None:
        retry_after = exc.headers.get("Retry-After")
        if retry_after is not None:
            try:
                parsed = float(retry_after.strip())
                if parsed >= 0:
                    return min(parsed, 30.0)
            except ValueError:
                pass
    return base_backoff * (2 ** attempt)


def fetch_with_retry(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    timeout: float = 20.0,
    max_retries: int = 3,
    base_backoff: float = 1.0,
    opener: Callable[..., object] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[int, bytes]:
    """Perform an HTTP request with exponential backoff on transient failures."""
    open_fn = opener if opener is not None else urllib.request.urlopen
    req_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        req_headers.update(headers)

    last_error: BaseException | None = None
    for attempt in range(max_retries + 1):
        req = urllib.request.Request(url, method=method, headers=req_headers)
        try:
            with open_fn(req, timeout=timeout) as resp:  # type: ignore[union-attr]
                status = getattr(resp, "status", 200)
                body = resp.read() if method != "HEAD" else b""
                return int(status), body
        except urllib.error.HTTPError as exc:
            try:
                if exc.code in RETRYABLE_HTTP_STATUSES and attempt < max_retries:
                    delay = _retry_delay(exc, attempt, base_backoff)
                    last_error = exc
                else:
                    body = exc.read() if hasattr(exc, "read") else b""
                    return int(exc.code), body
            finally:
                exc.close()
            sleep_fn(delay)
            continue
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < max_retries:
                sleep_fn(_retry_delay(exc, attempt, base_backoff))
                continue
            raise

    assert last_error is not None
    raise last_error


def check_single_link(
    url: str,
    *,
    timeout: float = 20.0,
    max_retries: int = 3,
    base_backoff: float = 1.0,
    opener: Callable[..., object] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[bool, int | None, str]:
    """Verify a single HTTPS URL using HEAD with GET fallback and retries."""
    try:
        status, _ = fetch_with_retry(
            url,
            method="HEAD",
            timeout=timeout,
            max_retries=max_retries,
            base_backoff=base_backoff,
            opener=opener,
            sleep_fn=sleep_fn,
        )
        if 200 <= status < 400:
            return True, status, ""
    except (urllib.error.URLError, TimeoutError, OSError):
        pass

    try:
        status, _ = fetch_with_retry(
            url,
            method="GET",
            timeout=timeout,
            max_retries=max_retries,
            base_backoff=base_backoff,
            opener=opener,
            sleep_fn=sleep_fn,
        )
        if 200 <= status < 400:
            return True, status, ""
        return False, status, f"Broken link ({status}): {url}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, None, f"Broken link ({exc}): {url}"


def check_links(
    text: str,
    *,
    timeout: float = 20.0,
    max_retries: int = 3,
    base_backoff: float = 1.0,
    max_workers: int = 6,
    quiet: bool = False,
    records: list[dict[str, object]] | None = None,
    opener: Callable[..., object] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[str]:
    """Verify all unique HTTPS URLs in the README."""
    urls = extract_https_urls(text)
    if not urls:
        return ["No HTTPS links found in README"]

    def _check(url: str) -> tuple[str, bool, int | None, str]:
        ok, status, err = check_single_link(
            url,
            timeout=timeout,
            max_retries=max_retries,
            base_backoff=base_backoff,
            opener=opener,
            sleep_fn=sleep_fn,
        )
        return url, ok, status, err

    if max_workers <= 1 or len(urls) <= 1:
        results = [_check(url) for url in urls]
    else:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=min(max_workers, len(urls))
        ) as pool:
            results = list(pool.map(_check, urls))

    errors: list[str] = []
    for url, ok, status, err in results:
        if records is not None:
            entry: dict[str, object] = {"url": url, "ok": ok, "status": status}
            if err:
                entry["error"] = err
            records.append(entry)
        if ok:
            if not quiet:
                print(f"OK ({status}): {url}")
        else:
            errors.append(err)
    return errors


def check_release_sync(
    text: str,
    *,
    owner: str = DEFAULT_OWNER,
    github_token: str | None = None,
    timeout: float = 20.0,
    max_retries: int = 3,
    base_backoff: float = 1.0,
    quiet: bool = False,
    records: list[dict[str, object]] | None = None,
    opener: Callable[..., object] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[str]:
    """Verify README release tags match each repo's latest GitHub Release tag."""
    refs = extract_repo_releases(text, owner=owner)
    if not refs:
        return [f"No versioned {owner} repository references found in README"]

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    errors: list[str] = []
    for ref in refs:
        api_url = (
            f"https://api.github.com/repos/{ref.owner}/{ref.repo}/releases/latest"
        )
        try:
            status, body = fetch_with_retry(
                api_url,
                method="GET",
                headers=headers,
                timeout=timeout,
                max_retries=max_retries,
                base_backoff=base_backoff,
                opener=opener,
                sleep_fn=sleep_fn,
            )
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            err = f"Failed to fetch latest release for {ref.owner}/{ref.repo}: {exc}"
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "repo": f"{ref.owner}/{ref.repo}",
                        "readme_version": ref.version,
                        "latest_tag": None,
                        "ok": False,
                        "error": err,
                    }
                )
            continue

        if status != 200:
            err = f"GitHub API returned HTTP {status} for {ref.owner}/{ref.repo} latest release"
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "repo": f"{ref.owner}/{ref.repo}",
                        "readme_version": ref.version,
                        "latest_tag": None,
                        "ok": False,
                        "error": err,
                    }
                )
            continue

        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            err = f"Invalid JSON from GitHub API for {ref.owner}/{ref.repo}: {exc}"
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "repo": f"{ref.owner}/{ref.repo}",
                        "readme_version": ref.version,
                        "latest_tag": None,
                        "ok": False,
                        "error": err,
                    }
                )
            continue

        latest_tag = payload.get("tag_name")
        if not isinstance(latest_tag, str) or not latest_tag:
            err = f"Missing tag_name in latest release response for {ref.owner}/{ref.repo}"
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "repo": f"{ref.owner}/{ref.repo}",
                        "readme_version": ref.version,
                        "latest_tag": None,
                        "ok": False,
                        "error": err,
                    }
                )
            continue

        if latest_tag != ref.version:
            err = (
                f"Line {ref.line_no}: release drift for {ref.owner}/{ref.repo}: "
                f"README lists {ref.version}, latest GitHub release is {latest_tag}"
            )
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "repo": f"{ref.owner}/{ref.repo}",
                        "readme_version": ref.version,
                        "latest_tag": latest_tag,
                        "ok": False,
                        "error": err,
                    }
                )
        else:
            if records is not None:
                records.append(
                    {
                        "repo": f"{ref.owner}/{ref.repo}",
                        "readme_version": ref.version,
                        "latest_tag": latest_tag,
                        "ok": True,
                    }
                )
            if not quiet:
                print(f"OK (release {latest_tag}): {ref.owner}/{ref.repo}")

    return errors


def check_tap_sync(
    text: str,
    *,
    owner: str = DEFAULT_OWNER,
    tap_repo: str = DEFAULT_TAP_REPO,
    tap_branch: str = DEFAULT_TAP_BRANCH,
    github_token: str | None = None,
    timeout: float = 20.0,
    max_retries: int = 3,
    base_backoff: float = 1.0,
    quiet: bool = False,
    records: list[dict[str, object]] | None = None,
    opener: Callable[..., object] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[str]:
    """Verify homebrew-tap Formula/<name>.rb versions match README release versions."""
    formulas = extract_tap_formulas(text, tap_repo=tap_repo)
    if not formulas:
        return [f"No Homebrew formulas listed for {tap_repo} in README"]

    readme_refs = {ref.repo: ref for ref in extract_repo_releases(text, owner=owner)}
    headers: dict[str, str] = {}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    errors: list[str] = []
    for name in formulas:
        ref = readme_refs.get(name)
        if ref is None:
            err = f"Homebrew tap formula '{name}' has no versioned {owner}/{name} entry in README"
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "formula": name,
                        "readme_version": None,
                        "tap_version": None,
                        "ok": False,
                        "error": err,
                    }
                )
            continue

        raw_url = (
            f"https://raw.githubusercontent.com/{tap_repo}/{tap_branch}/Formula/{name}.rb"
        )
        try:
            status, body = fetch_with_retry(
                raw_url,
                method="GET",
                headers=headers or None,
                timeout=timeout,
                max_retries=max_retries,
                base_backoff=base_backoff,
                opener=opener,
                sleep_fn=sleep_fn,
            )
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            err = f"Failed to fetch {tap_repo} Formula/{name}.rb: {exc}"
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "formula": name,
                        "readme_version": ref.version,
                        "tap_version": None,
                        "ok": False,
                        "error": err,
                    }
                )
            continue

        if status != 200:
            err = f"HTTP {status} fetching {tap_repo} Formula/{name}.rb"
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "formula": name,
                        "readme_version": ref.version,
                        "tap_version": None,
                        "ok": False,
                        "error": err,
                    }
                )
            continue

        try:
            formula_text = body.decode("utf-8")
        except UnicodeDecodeError as exc:
            err = f"Invalid UTF-8 in {tap_repo} Formula/{name}.rb: {exc}"
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "formula": name,
                        "readme_version": ref.version,
                        "tap_version": None,
                        "ok": False,
                        "error": err,
                    }
                )
            continue

        tap_version = parse_formula_version(formula_text)
        if tap_version is None:
            err = f"Missing version declaration in {tap_repo} Formula/{name}.rb"
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "formula": name,
                        "readme_version": ref.version,
                        "tap_version": None,
                        "ok": False,
                        "error": err,
                    }
                )
            continue

        if tap_version != ref.version:
            err = (
                f"Line {ref.line_no}: homebrew-tap drift for {name}: "
                f"README lists {ref.version}, {tap_repo} Formula/{name}.rb declares {tap_version}"
            )
            errors.append(err)
            if records is not None:
                records.append(
                    {
                        "formula": name,
                        "readme_version": ref.version,
                        "tap_version": tap_version,
                        "ok": False,
                        "error": err,
                    }
                )
        else:
            if records is not None:
                records.append(
                    {
                        "formula": name,
                        "readme_version": ref.version,
                        "tap_version": tap_version,
                        "ok": True,
                    }
                )
            if not quiet:
                print(f"OK (tap {tap_version}): {tap_repo}/Formula/{name}.rb")

    return errors


def check_feed_coverage(
    text: str,
    *,
    feed_url: str = DEFAULT_FEED_URL,
    section_title: str = "Technical Write-Ups",
    timeout: float = 20.0,
    max_retries: int = 3,
    base_backoff: float = 1.0,
    quiet: bool = False,
    records: list[dict[str, object]] | None = None,
    opener: Callable[..., object] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[str]:
    """Verify Technical Write-Ups covers every entry published in feed.xml."""
    try:
        status, body = fetch_with_retry(
            feed_url,
            method="GET",
            timeout=timeout,
            max_retries=max_retries,
            base_backoff=base_backoff,
            opener=opener,
            sleep_fn=sleep_fn,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if not quiet:
            print(
                f"WARN: skipping feed coverage check (could not fetch {feed_url}: {exc})",
                file=sys.stderr,
            )
        return []

    if status != 200:
        if not quiet:
            print(
                f"WARN: skipping feed coverage check ({feed_url} returned HTTP {status})",
                file=sys.stderr,
            )
        return []

    try:
        entries = parse_feed_entries(body)
    except ET.ParseError as exc:
        if not quiet:
            print(
                f"WARN: skipping feed coverage check (invalid XML in {feed_url}: {exc})",
                file=sys.stderr,
            )
        return []

    readme_urls = {url.rstrip("/") for url in extract_section_urls(text, section_title)}
    errors: list[str] = []
    for entry in entries:
        normalized = entry.url.rstrip("/")
        present = normalized in readme_urls
        if records is not None:
            records.append(
                {
                    "url": entry.url,
                    "title": entry.title,
                    "present": present,
                }
            )
        if not present:
            label = f" ({entry.title})" if entry.title else ""
            errors.append(
                f"Missing feed entry in '{section_title}': {entry.url}{label}"
            )
        elif not quiet:
            print(f"OK (feed entry): {entry.url}")

    return errors


def parse_sitemap_urls(xml_bytes: bytes) -> list[str]:
    """Parse sitemap.xml and return deduplicated <loc> URLs in document order."""
    root = ET.fromstring(xml_bytes)

    def local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    if local_name(root.tag) != "urlset":
        raise ET.ParseError(f"Expected <urlset> root element, got <{local_name(root.tag)}>")

    urls: list[str] = []
    seen: set[str] = set()
    for elem in root:
        if local_name(elem.tag) != "url":
            continue
        for child in elem:
            if local_name(child.tag) == "loc" and child.text:
                loc = child.text.strip()
                if loc and loc not in seen:
                    seen.add(loc)
                    urls.append(loc)
    return urls


def _normalize_page_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/")
    return f"{scheme}://{netloc}{path}"


def _is_sitemap_page_url(url: str, site_origin: str) -> bool:
    parsed = urllib.parse.urlsplit(url)
    origin = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
    if origin != site_origin.lower():
        return False
    lower_path = parsed.path.lower()
    return not lower_path.endswith(NON_HTML_ASSET_SUFFIXES)


def check_sitemap_alignment(
    text: str,
    *,
    sitemap_url: str = DEFAULT_SITEMAP_URL,
    case_study_prefix: str = "/case-studies/",
    section_title: str = "Technical Write-Ups",
    require_all_case_studies: bool = True,
    timeout: float = 20.0,
    max_retries: int = 3,
    base_backoff: float = 1.0,
    quiet: bool = False,
    records: list[dict[str, object]] | None = None,
    opener: Callable[..., object] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[str]:
    """Verify site page URLs in README match sitemap.xml and no case-study page is omitted."""
    try:
        status, body = fetch_with_retry(
            sitemap_url,
            method="GET",
            timeout=timeout,
            max_retries=max_retries,
            base_backoff=base_backoff,
            opener=opener,
            sleep_fn=sleep_fn,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return [f"Failed to fetch sitemap {sitemap_url}: {exc}"]

    if status != 200:
        return [f"Sitemap {sitemap_url} returned HTTP {status}"]

    try:
        sitemap_urls = parse_sitemap_urls(body)
    except ET.ParseError as exc:
        return [f"Invalid XML in sitemap {sitemap_url}: {exc}"]

    if not sitemap_urls:
        return [f"Sitemap {sitemap_url} contains no <loc> URLs"]

    parsed_sm = urllib.parse.urlsplit(sitemap_url)
    site_origin = f"{parsed_sm.scheme.lower()}://{parsed_sm.netloc.lower()}"
    sitemap_norm = {_normalize_page_url(url): url for url in sitemap_urls}

    errors: list[str] = []

    for url in extract_https_urls(text):
        if not _is_sitemap_page_url(url, site_origin):
            continue
        in_sitemap = _normalize_page_url(url) in sitemap_norm
        if records is not None:
            records.append(
                {
                    "direction": "readme_to_sitemap",
                    "url": url,
                    "ok": in_sitemap,
                }
            )
        if not in_sitemap:
            errors.append(
                f"README links to {url} which is missing from {sitemap_url}"
            )
        elif not quiet:
            print(f"OK (sitemap page): {url}")

    if not require_all_case_studies:
        return errors

    section_urls_norm = {
        _normalize_page_url(url) for url in extract_section_urls(text, section_title)
    }
    for loc in sitemap_urls:
        path = urllib.parse.urlsplit(loc).path
        if not (path.startswith(case_study_prefix) and path.endswith(".html")):
            continue
        in_readme = _normalize_page_url(loc) in section_urls_norm
        if records is not None:
            records.append(
                {
                    "direction": "sitemap_to_readme",
                    "url": loc,
                    "ok": in_readme,
                }
            )
        if not in_readme:
            errors.append(
                f"Sitemap case study missing from '{section_title}': {loc}"
            )
        elif not quiet:
            print(f"OK (sitemap case study): {loc}")

    return errors


def count_visible_words(text: str) -> int:
    """Count visible words in Markdown outside URLs and formatting syntax."""
    plain = MARKDOWN_LINK_RE.sub(r"\g<label>", text)
    plain = HTTPS_URL_RE.sub("", plain)
    plain = re.sub(r"[`*_#|]", " ", plain)
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'./+-]*", plain))


def check_max_words(text: str, max_words: int) -> list[str]:
    """Enforce a maximum visible word count to prevent profile bloat."""
    count = count_visible_words(text)
    if count > max_words:
        return [
            f"README visible word count is {count}, exceeding --max-words {max_words}"
        ]
    return []


def run_offline_checks(
    text: str, *, base_dir: Path | None = None, max_words: int | None = None
) -> list[str]:
    """Run all offline hygiene and structure checks."""
    errors: list[str] = []
    errors.extend(check_dashes(text))
    errors.extend(check_trailing_whitespace(text))
    errors.extend(check_no_shields_badges(text))
    errors.extend(check_markdown_tables(text))
    errors.extend(check_markdown_links(text, base_dir=base_dir))
    if max_words is not None:
        errors.extend(check_max_words(text, max_words))
    return errors


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify profile README hygiene, links, and release/feed/tap/sitemap sync."
    )
    parser.add_argument(
        "--readme",
        type=Path,
        default=Path("README.md"),
        help="Path to the README file to check (default: README.md).",
    )
    parser.add_argument(
        "--check-links",
        action="store_true",
        help="Verify all HTTPS links with retry and exponential backoff.",
    )
    parser.add_argument(
        "--check-releases",
        action="store_true",
        help="Verify GitHub release tags and feed.xml Technical Write-Ups coverage.",
    )
    parser.add_argument(
        "--check-tap",
        action="store_true",
        help="Verify homebrew-tap Formula/*.rb versions match README release versions.",
    )
    parser.add_argument(
        "--check-sitemap",
        action="store_true",
        help="Verify README site links and Technical Write-Ups align with sitemap.xml.",
    )
    parser.add_argument(
        "--curated",
        action="store_true",
        help="Allow curated write-up subsets (verify linked site pages exist in sitemap without requiring every post).",
    )
    parser.add_argument(
        "--max-words",
        type=int,
        default=None,
        help="Fail if visible README word count exceeds this limit.",
    )
    parser.add_argument(
        "--tap-repo",
        default=DEFAULT_TAP_REPO,
        help=f"GitHub owner/repo for Homebrew tap checks (default: {DEFAULT_TAP_REPO}).",
    )
    parser.add_argument(
        "--tap-branch",
        default=DEFAULT_TAP_BRANCH,
        help=f"Branch name in homebrew-tap to inspect (default: {DEFAULT_TAP_BRANCH}).",
    )
    parser.add_argument(
        "--feed-url",
        default=DEFAULT_FEED_URL,
        help=f"Atom/RSS feed URL for write-up coverage check (default: {DEFAULT_FEED_URL}).",
    )
    parser.add_argument(
        "--sitemap-url",
        default=DEFAULT_SITEMAP_URL,
        help=f"Sitemap XML URL for page/case-study alignment check (default: {DEFAULT_SITEMAP_URL}).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit machine-readable JSON report to stdout.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="Per-request HTTP timeout in seconds (default: 10).",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=3,
        help="Maximum retries on transient HTTP 429/5xx or network errors (default: 3).",
    )
    parser.add_argument(
        "--backoff",
        type=float,
        default=1.0,
        help="Initial exponential backoff delay in seconds (default: 1.0).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=6,
        help="Maximum concurrent workers for --check-links (default: 6).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    text = args.readme.read_text(encoding="utf-8")
    quiet = bool(args.as_json)

    offline_errors = run_offline_checks(
        text, base_dir=args.readme.parent, max_words=args.max_words
    )
    errors: list[str] = list(offline_errors)
    checks_summary: dict[str, object] = {
        "offline": {
            "ok": not offline_errors,
            "errors": offline_errors,
        }
    }

    if args.check_links:
        link_records: list[dict[str, object]] = []
        link_errors = check_links(
            text,
            timeout=args.timeout,
            max_retries=args.retries,
            base_backoff=args.backoff,
            max_workers=args.workers,
            quiet=quiet,
            records=link_records,
        )
        errors.extend(link_errors)
        checks_summary["links"] = {
            "checked": len(link_records),
            "ok": not link_errors,
            "results": link_records,
        }

    token = os.environ.get("GITHUB_TOKEN") or None

    if args.check_releases:
        release_records: list[dict[str, object]] = []
        release_errors = check_release_sync(
            text,
            github_token=token,
            timeout=args.timeout,
            max_retries=args.retries,
            base_backoff=args.backoff,
            quiet=quiet,
            records=release_records,
        )
        errors.extend(release_errors)
        checks_summary["releases"] = {
            "checked": len(release_records),
            "ok": not release_errors,
            "results": release_records,
        }

        if not args.curated:
            feed_records: list[dict[str, object]] = []
            feed_errors = check_feed_coverage(
                text,
                feed_url=args.feed_url,
                timeout=args.timeout,
                max_retries=args.retries,
                base_backoff=args.backoff,
                quiet=quiet,
                records=feed_records,
            )
            errors.extend(feed_errors)
            checks_summary["feed"] = {
                "checked": len(feed_records),
                "ok": not feed_errors,
                "results": feed_records,
            }

    if args.check_tap:
        tap_records: list[dict[str, object]] = []
        tap_errors = check_tap_sync(
            text,
            tap_repo=args.tap_repo,
            tap_branch=args.tap_branch,
            github_token=token,
            timeout=args.timeout,
            max_retries=args.retries,
            base_backoff=args.backoff,
            quiet=quiet,
            records=tap_records,
        )
        errors.extend(tap_errors)
        checks_summary["tap"] = {
            "repo": args.tap_repo,
            "branch": args.tap_branch,
            "checked": len(tap_records),
            "ok": not tap_errors,
            "results": tap_records,
        }

    if args.check_sitemap:
        sitemap_records: list[dict[str, object]] = []
        sitemap_errors = check_sitemap_alignment(
            text,
            sitemap_url=args.sitemap_url,
            require_all_case_studies=not args.curated,
            timeout=args.timeout,
            max_retries=args.retries,
            base_backoff=args.backoff,
            quiet=quiet,
            records=sitemap_records,
        )
        errors.extend(sitemap_errors)
        checks_summary["sitemap"] = {
            "sitemap_url": args.sitemap_url,
            "checked": len(sitemap_records),
            "ok": not sitemap_errors,
            "results": sitemap_records,
        }

    if args.as_json:
        report = {
            "readme": str(args.readme),
            "ok": not errors,
            "error_count": len(errors),
            "errors": errors,
            "checks": checks_summary,
        }
        print(json.dumps(report, indent=2))
        return 1 if errors else 0

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    print(f"README checks passed for {args.readme}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
