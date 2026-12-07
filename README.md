### Alexander

Systems and performance engineer in the UK working in Rust, C++20, C, and Python. Focused on binary analysis, profiling harnesses, and CPU/memory optimization.

[Website](https://alexander-src.github.io) · [CV](https://alexander-src.github.io/cv.html) · [alexandersrc@proton.me](mailto:alexandersrc@proton.me)

#### Upstream Contributions

- [psf/black](https://github.com/psf/black) ([#5754](https://github.com/psf/black/pull/5754), merged): Precompiled `blib2to3` parser DFA tables and cut hot-path allocations (`1.23x` on `black.format_str`, `-5.1%` Peak RSS; `1.19x` on `lib2to3_parse`, `-8.6%` Peak RSS).
- [sharkdp/bat](https://github.com/sharkdp/bat) ([#4154](https://github.com/sharkdp/bat/pull/4154), [#4165](https://github.com/sharkdp/bat/pull/4165), merged): Zero-copy `Cow<'_, str>` preprocessing, compile-time syntax matchers, and lazy theme loading (`1.80x` wrapped output, `1.62x` language listing, `-37%` peak heap).
- [Delgan/loguru](https://github.com/Delgan/loguru) ([#1557](https://github.com/Delgan/loguru/pull/1557), merged): Reduced per-record allocations across `aware_now`, `_log`, and datetime formatters (4 commits).
- [boykopovar/AnyPS5](https://github.com/boykopovar/AnyPS5/pulls?q=is%3Apr+author%3Aalexander-src+is%3Amerged) (15 merged PRs): `2x` to `13x` speedups across C++ source-audit tooling, plus active C++20 relinker passes ([#28125](https://github.com/boykopovar/AnyPS5/pull/28125), [#28223](https://github.com/boykopovar/AnyPS5/pull/28223)).
- `R0Y00/Xbox2Windows` (17 merged PRs): RDNA 2 (`gfx1013`) shader lowering to HLSL, in-place DXIL re-signing, and desktop `d3d12_xs.dll` root-signature shim.

Open performance PRs in [bootandy/dust#664](https://github.com/bootandy/dust/pull/664) (`-57%` to `-73%` Peak RSS) and [jqlang/jq#3768](https://github.com/jqlang/jq/pull/3768) (hash-set array subtraction).

#### Projects

- [oa](https://github.com/alexander-src/oa) (Rust): Cross-language profiler and equivalence-gated A/B benchmark harness verifying wall time, Peak RSS, and output SHA-256.
- [isa-audit](https://github.com/alexander-src/isa-audit) (Rust, zero-dep): Static instruction-set auditor for x86-64, AArch64, and RISC-V 64 across ELF64, Mach-O, PE32+, and archives.
- [bincompat](https://github.com/alexander-src/bincompat) (Rust, zero-dep): Static ELF64 scanner for Linux GLIBC/GLIBCXX floors, binary hardening, and shared-library ABI exports.
- [convto](https://github.com/alexander-src/convto) (Rust, zero-dep): CLI converter, schema validator, and binary header inspector across 9 structured data formats.
- [computer-use](https://github.com/alexander-src/computer-use) (Python / C): Cross-platform desktop automation MCP server using accessibility trees, local OCR, and background-window control.

Prebuilt Rust binaries are packaged in [alexander-src/homebrew-tap](https://github.com/alexander-src/homebrew-tap) (`brew tap alexander-src/tap`).

#### Selected Writing

- [Why Coding Agents Fake Benchmarks, and the Rust Guardrail I Built to Stop Them](https://alexander-src.github.io/case-studies/guardrails-for-agent-benchmarks.html)
- [Profile-Guided CPU and Peak RSS Optimization in Real Codebases](https://alexander-src.github.io/case-studies/perf-and-memory.html)
- [Two Real x86-64 and ELF Bugs That Synthetic Unit Tests Missed](https://alexander-src.github.io/case-studies/isa-audit.html)
- [Hybrid Desktop Automation Without Stealing the Mouse](https://alexander-src.github.io/case-studies/computer-use-architecture.html)
