### Alexander

CS student in London building systems tools, MCP servers, profilers, and binary analyzers in Rust, C, C++20, and Python. Mostly focused on CPU and memory optimization, ELF/x86-64 internals, and native desktop automation.

[Website](https://alexander-src.github.io) · [CV](https://alexander-src.github.io/cv.html) · [alexandersrc@proton.me](mailto:alexandersrc@proton.me)

#### Projects

- [computer-use](https://github.com/alexander-src/computer-use) (Python, C): Local stdio MCP server for Linux (Wayland/X11), Windows, and macOS desktop control with background window attach, 120Hz AI cursor, accessibility diffs, and local OCR.
- [oa](https://github.com/alexander-src/oa) (Rust): Cross-language profiler and A/B benchmark harness gating wall time, Peak RSS, and output SHA-256.
- [isa-audit](https://github.com/alexander-src/isa-audit) (Rust, zero-dep): Static x86-64, AArch64, and RISC-V 64 ISA auditor across ELF64, Mach-O, and PE32+.
- [bincompat](https://github.com/alexander-src/bincompat) (Rust, zero-dep): Static ELF64 scanner for GLIBC/GLIBCXX floors, binary hardening, and ABI exports.
- [convto](https://github.com/alexander-src/convto) (Rust, zero-dep): CLI converter, JSON Schema validator, and header inspector across 9 data formats.

Homebrew formulas: [alexander-src/homebrew-tap](https://github.com/alexander-src/homebrew-tap) (`brew tap alexander-src/tap`).

#### Merged Upstream Work

- [m4b/goblin](https://github.com/m4b/goblin) ([#556](https://github.com/m4b/goblin/pull/556), [#559](https://github.com/m4b/goblin/pull/559)): Bounds-checked Mach-O reexport ordinals in `ExportInfo::parse` and checked arithmetic for `LC_MAIN` entry addresses.
- [gabime/spdlog](https://github.com/gabime/spdlog) ([#3718](https://github.com/gabime/spdlog/pull/3718)): Cached per-second time runs in `pattern_formatter` and 2-digit LUT (`1.55x` across 1.8M log messages).
- [dandavison/delta](https://github.com/dandavison/delta) ([#2368](https://github.com/dandavison/delta/pull/2368)): `AlignWorkspace`, pre-tokenization pruning, lockstep style sweep, and highlighter reuse (`1.86x` across 14.5k diff lines).
- [psf/black](https://github.com/psf/black) ([#5754](https://github.com/psf/black/pull/5754)): Precompiled `blib2to3` DFA tables and allocation cuts (`1.23x` `format_str`, `-5.1%` RSS; `1.19x` parse, `-8.6%` RSS).
- [sharkdp/bat](https://github.com/sharkdp/bat) ([#4154](https://github.com/sharkdp/bat/pull/4154), [#4165](https://github.com/sharkdp/bat/pull/4165)): `Cow<'_, str>` preprocessing, build-time syntax matchers, lazy themes (`1.80x` wrapped, `1.62x` list, `-37%` peak heap).
- [Delgan/loguru](https://github.com/Delgan/loguru) ([#1557](https://github.com/Delgan/loguru/pull/1557)): Per-record allocation cuts in `aware_now`, `_log`, and datetime formatters.
- [boykopovar/AnyPS5](https://github.com/boykopovar/AnyPS5/pulls?q=is%3Apr+author%3Aalexander-src+is%3Amerged) (17 merged): streaming AMD64 matcher ([#28125](https://github.com/boykopovar/AnyPS5/pull/28125)), `consteval` `X64InstructionDecoder` ([#28223](https://github.com/boykopovar/AnyPS5/pull/28223)), and `2x`-`13x` tooling speedups.

#### Selected Writing

- [Hybrid desktop automation without stealing the mouse](https://alexander-src.github.io/case-studies/computer-use-architecture.html)
- [Stopping benchmark gaming in automated optimization loops](https://alexander-src.github.io/case-studies/guardrails-for-agent-benchmarks.html)
- [CPU and Peak RSS profiling notes across open-source codebases](https://alexander-src.github.io/case-studies/perf-and-memory.html)
- [x86-64 and ELF edge cases missed by synthetic tests](https://alexander-src.github.io/case-studies/isa-audit.html)
