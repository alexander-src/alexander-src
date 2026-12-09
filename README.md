### Alexander

CS student based in London, currently writing various system programs, MCP servers, profilers and other binary-related tools, mostly in Rust, C, C++20 and some Python. Mostly interested in tracking down and understanding performance limitations, ELF format, various x86-64 features and low-level approaches, and general native automation on the desktop.

[Website](https://alexander-src.github.io) · [CV](https://alexander-src.github.io/cv.html) · [alexandersrc@proton.me](mailto:alexandersrc@proton.me)

#### Projects

- [computer-use](https://github.com/alexander-src/computer-use) (Python, C): Local stdio MCP server for native Linux (Wayland/X11), Windows, and macOS desktop control with background window attach, independent 120Hz AI cursor, native accessibility diffs, and local OCR.
- [oa](https://github.com/alexander-src/oa) (Rust): Cross-language profiler and A/B benchmark harness that gates wall time, Peak RSS, and output SHA-256.
- [isa-audit](https://github.com/alexander-src/isa-audit) (Rust, zero-dep): Static instruction-set auditor for x86-64, AArch64, and RISC-V 64 across ELF64, Mach-O, and PE32+ binaries.
- [bincompat](https://github.com/alexander-src/bincompat) (Rust, zero-dep): Static ELF64 scanner for Linux GLIBC/GLIBCXX symbol floors, binary hardening, and ABI exports.
- [convto](https://github.com/alexander-src/convto) (Rust, zero-dep): CLI converter, schema validator, and binary header inspector across 9 structured data formats.

Homebrew formulas for the Rust CLIs live in [alexander-src/homebrew-tap](https://github.com/alexander-src/homebrew-tap) (`brew tap alexander-src/tap`).

#### Merged Upstream Work

- [psf/black](https://github.com/psf/black) ([#5754](https://github.com/psf/black/pull/5754)): Precompiled `blib2to3` parser DFA tables and cut hot-path allocations (`1.23x` faster `black.format_str`, `-5.1%` Peak RSS; `1.19x` faster `lib2to3_parse`, `-8.6%` Peak RSS).
- [sharkdp/bat](https://github.com/sharkdp/bat) ([#4154](https://github.com/sharkdp/bat/pull/4154), [#4165](https://github.com/sharkdp/bat/pull/4165)): Zero-copy `Cow<'_, str>` preprocessing, compile-time syntax matchers, and lazy theme loading (`1.80x` wrapped output, `1.62x` language listing, `-37%` peak heap).
- [Delgan/loguru](https://github.com/Delgan/loguru) ([#1557](https://github.com/Delgan/loguru/pull/1557)): Cut per-record allocations in `aware_now`, `_log`, and datetime formatters.
- [boykopovar/AnyPS5](https://github.com/boykopovar/AnyPS5/pulls?q=is%3Apr+author%3Aalexander-src+is%3Amerged) (16 merged PRs): `consteval` single-pass `X64InstructionDecoder` ([#28223](https://github.com/boykopovar/AnyPS5/pull/28223)) and `2x` to `13x` speedups across C++20 tooling and relinker passes.

#### Notes

- [Hybrid desktop automation without stealing the mouse](https://alexander-src.github.io/case-studies/computer-use-architecture.html)
- [Stopping benchmark gaming in automated optimization loops](https://alexander-src.github.io/case-studies/guardrails-for-agent-benchmarks.html)
- [CPU and Peak RSS profiling notes across open-source codebases](https://alexander-src.github.io/case-studies/perf-and-memory.html)
- [x86-64 and ELF edge cases missed by synthetic tests](https://alexander-src.github.io/case-studies/isa-audit.html)
