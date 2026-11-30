### Alexander (`alexander-src`)

Systems software and performance engineer in the UK working in Rust, C++20, C, and Python. I build static ELF64/x86-64 analysis tools, profiling and benchmarking harnesses, and profile-guided CPU and memory optimizations for open-source projects.

Site: [alexander-src.github.io](https://alexander-src.github.io) · CV: [alexander-src.github.io/cv.html](https://alexander-src.github.io/cv.html) · Homebrew: `brew tap alexander-src/tap`

#### Projects

| Repository | Stack | Scope |
| --- | --- | --- |
| [oa](https://github.com/alexander-src/oa) (`v0.14.0`) | Rust | Guardrail that stops coding agents from faking benchmarks, loosening tests, or bloating RAM (CLI, 19-tool `oa mcp`, `oa suite` with `oa.toml` budgets and `--init`, `oa profile-diff`, `env_audit`, `oa bisect`, `oa trend`, PowerShell completions, composite `action.yml` suite mode, `2.12x` HTML / `-49.2%` RSS). |
| [isa-audit](https://github.com/alexander-src/isa-audit) (`v0.8.0`) | Rust (zero-dep) | Static 3-arch (x86-64, AArch64, RISC-V 64) ISA disassembler and CI gate across ELF64, Mach-O/Fat, and PE32+ (73 features, 19 profiles, custom TOML `[profiles.<name>]`, `--show-offsets`, composite `action.yml`, `8.72x` x86-64 scan / `-41.1%` RSS, `2.21x` single-core / `8,289 MiB/s` multi-core RV64). `#![forbid(unsafe_code)]`. |
| [bincompat](https://github.com/alexander-src/bincompat) (`v0.6.0`) | Rust (zero-dep) | Static ELF64 scanner for Linux `GLIBC`/`GLIBCXX`/musl floors, CET/BTI/PAC hardening, `DT_VERDEF` DSO `exports`/`diff` (`BC201`..`BC203`, 26 rules), transitive `check --tree`, PowerShell completions, composite `action.yml`, JSON/HTML/SARIF reports (`4.21x` scan / `-44.7%` RSS). |
| [convto](https://github.com/alexander-src/convto) (`v0.6.0`) | Rust (zero-dep) | Zero-dependency safe Rust converter and shrinker across 9 formats (JSON, JSONL, YAML, TOML, INI, ENV, XML, CSV, TSV) with `validate`, deep `merge`, atomic `fmt`, Kahan `stats`, semantic `diff`, `query`, binary header `info` probes (TAR, SQLite 3, ELF/Mach-O/PE, ZIP64, MP4), and `62.14x` `json->toml` / `-65.2%` RSS. |
| [computer-use](https://github.com/alexander-src/computer-use) (`v2.11.0`) | Python / C | Standalone desktop automation MCP server (Linux, Windows, macOS) with 4.5 ms capture, 120Hz AI cursor, multi-region diff boxes, spatial OCR lines, app policy guard, window/area ROI `desktop_observe`, `--doctor`, `--schema`, and `0o600`+`O_NOFOLLOW` audit logs. |
| [homebrew-tap](https://github.com/alexander-src/homebrew-tap) | Ruby | 4-arch prebuilt Homebrew formulas (`oa`, `bincompat`, `convto`, `isa-audit`) with bundled `man(1)` pages, offline completeness reports (`tap_report.py`), binary-header checks, and automated SHA-256 CI. |

#### Selected Upstream Contributions

Every optimization below was verified with interleaved A/B timing (`p < 0.001`), full upstream test suites, and identical output SHA-256 hashes.

| Repository | PR | Status | Measured Change |
| --- | --- | --- | --- |
| `sharkdp/bat` | [#4154](https://github.com/sharkdp/bat/pull/4154) | Merged (`v0.26.0`) | Zero-copy `Cow<'_, str>` preprocessor and ASCII printer fast path; `1.80x` wrapped output, `1.32x` `--show-all`. |
| `sharkdp/bat` | [#4165](https://github.com/sharkdp/bat/pull/4165) | Open | Compile-time fast syntax matchers/prefilters, lazy theme set loading, and 64 KiB buffered output; `2.97x` plain/piped (`-88.7%` peak-live heap), `1.70x` full style. |
| `Delgan/loguru` | [#1557](https://github.com/Delgan/loguru/pull/1557) | Merged | 4 benchmarked commits cutting per-record allocations in `aware_now`, `_log`, and ISO/HMS datetime formatters (`22/22` checks). |
| `boykopovar/AnyPS5` | [Merged PRs](https://github.com/boykopovar/AnyPS5/pulls?q=is%3Apr+author%3Aalexander-src+is%3Amerged) | Merged | Performance and static-analysis speedups across `debt_report`, `check_conventions`, `guest_pointer_audit`, and `env_reference`. |
| `R0Y00/Xbox2Windows` | [Merged PRs](https://github.com/R0Y00/Xbox2Windows/pulls?q=is%3Apr+author%3Aalexander-src+is%3Amerged) | Merged | RDNA 2 (`gfx1013`) shader lowering in `pixel_aot`, DXIL container re-signing, and desktop `d3d12_xs.dll` root-signature shim. |
| `bootandy/dust` | [#664](https://github.com/bootandy/dust/pull/664) | Open | Streaming top-k directory walk; `1.56x` to `2.33x` faster, `-56.6%` to `-72.6%` Peak RSS on 205k files (`90/90` tests). |
| `jqlang/jq` | [#3768](https://github.com/jqlang/jq/pull/3768) | Open | Open-addressed hash set for large array subtraction (`binop_minus`); `25.3x` to `124.4x` faster, ASan/LSan/UBSan clean. |
| `boykopovar/AnyPS5` | [#28125](https://github.com/boykopovar/AnyPS5/pull/28125) | Approved | Streaming `Amd64OnlyInstructionMatcher` and opcode dispatch; `3.26x` to `5.03x` faster, `-67.0%` Peak RSS (`164.9 -> 54.4 MiB`). |
| `boykopovar/AnyPS5` | [#28223](https://github.com/boykopovar/AnyPS5/pull/28223) | Approved | `consteval` LUTs and single-pass `X64InstructionDecoder`; `1.43x` `Decode`, `1.70x` `DecodeInstruction` (~9M insns, 472k-vector diff check). |
| `sharkdp/hexyl` | [#301](https://github.com/sharkdp/hexyl/pull/301) | Open | Precomputed byte/color LUTs and 64 KiB batch rendering; `3.3x` to `7.3x` faster (`hyperfine`), bit-identical output. |

#### Technical Write-Ups

- [Nine Formats, Binary Header Probes, and a 62x Serializer Rewrite in Safe Rust (`convto`)](https://alexander-src.github.io/case-studies/convto-zero-dep-format-engine.html) (9 structured formats, TAR/SQLite 3/ELF/Mach-O/PE/ZIP64/MP4 probes, fuzz-caught XML UTF-8 fix, `oa`-verified `62.14x` speedups)
- [Extending a Zero-Dependency ISA Auditor to 3 OS Formats and 3 CPU Architectures](https://alexander-src.github.io/case-studies/multi-os-multi-arch-isa-audit.html) (ELF64, Mach-O/Universal Fat, and PE32+ across x86-64, AArch64, and RISC-V 64; 73 features, 19 profiles)
- [Dogfooding `oa` on Three Zero-Dependency Rust Tools](https://alexander-src.github.io/case-studies/dogfooding-oa-three-rust-tools.html) (`oa compare` Pareto wins: `convto` `62.14x` / `-65.2%` RSS, `isa-audit` `8.72x` on `libLLVM.so.23.1`, `bincompat` `4.21x` / `-44.7%` RSS, SHA-256 identical)
- [Static ELF64 ABI and Hardening Gating in Zero-Dependency Rust (`bincompat`)](https://alexander-src.github.io/case-studies/bincompat-elf-abi-gate.html)
- [Hybrid Desktop Automation Without Stealing the Mouse (`computer-use`)](https://alexander-src.github.io/case-studies/computer-use-architecture.html)
- [Why Coding Agents Fake Benchmarks, and the Rust Guardrail I Built to Stop Them](https://alexander-src.github.io/case-studies/guardrails-for-agent-benchmarks.html)
- [Profile-Guided CPU and Peak RSS Optimization in Real Codebases](https://alexander-src.github.io/case-studies/perf-and-memory.html)
- [Building a Zero-Dependency x86-64 Instruction Auditor in Rust (`isa-audit`)](https://alexander-src.github.io/case-studies/isa-audit.html)
