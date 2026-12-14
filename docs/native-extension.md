# Native extension

RC's hourly thermal loops run in a Rust extension (`epsm_rc._core_rs`) built
with [PyO3](https://pyo3.rs) and [maturin](https://www.maturin.rs). The public
interface stays in Python: functions, classes, signatures and module exports are
the same with or without the extension's fast paths.

## What runs natively

- The 5R1C kernel (`rust/src/iso13790.rs`): heat flows, node temperatures,
  timestep and heating-demand interpolation.
- The single-domain annual loop (`rust/src/domain.rs`), called from
  `epsm_rc.platform` with the prepared hourly inputs.
- The coupled multi-domain active-set solver (`rust/src/coupled.rs`), used by
  `simulate_conditioned_domains` for buildings such as a conditioned basement.
- Standalone `Building5R1C.simulate` and single-step `calc_heating_demand`.

Python keeps the reference equations. When a public method or numerical helper
that the extension replaces is overridden, on an instance, class or subclass,
RC uses the Python path so the override keeps its meaning. Radiation, optics and
gain preparation run in Python.

## Accuracy

Native results agree with the Python implementation within a 0.1% relative
tolerance; bitwise IEEE-754 identity is not required. In practice the measured
differences are far smaller (around 1e-13 % for annual scalars on the benchmark
fixtures). Structural and identity checks are exact. The hash of the native
binary is part of each calculation's provenance.

## Installing

A matching wheel needs no Rust toolchain. Each platform has one stable-ABI
(`abi3`) wheel, built with PyO3's `abi3-py310` feature, which installs on
CPython 3.10 and every newer CPython:

```sh
python -m pip install /path/to/epsm_rc-<version>-<tag>.whl
```

Building from source, including an editable checkout, needs a stable Rust
toolchain and a native linker. In an activated virtual environment:

```sh
python -m pip install ".[dev]"
python -m pip install build
python -m build
```

`python -m build` creates an sdist and builds the wheel from it. After changing
Rust sources, rebuild the installed extension with
`python -m pip install --force-reinstall --no-deps .`, or install maturin and run
`maturin develop --release --locked`.

The distribution version is static in `pyproject.toml` (`[project] version`),
so metadata tools such as the EPSM platform guard read it without building.
Keep it equal to `Cargo.toml`, the root package entry in `Cargo.lock` and
`src/epsm_rc/_version.py`; `tests/unit/test_public_readiness.py` checks that all
four agree.

## Layout

- Python source: `src/epsm_rc/` (`[tool.maturin] python-source = "src"`,
  `module-name = "epsm_rc._core_rs"`).
- Rust crate: `Cargo.toml` at the repository root, sources in `rust/src/`.
  `bindings.rs` owns Python conversion; the kernels use the named forcing,
  control and state structs in `types.rs`.
- Model values cross the boundary only through
  `Building5R1C._native_parameters()` and `_apply_native_state()`, keyed by
  `Core5R1C` field names. `_core_rs` exports the expected keys
  (`NATIVE_*_PARAMETERS`, `NATIVE_FORCING_COLUMNS`) and rejects a missing or
  unexpected key by name. Shapes are checked before any state changes.
- Deterministic batches release the GIL. Prepared immutable buffers are
  borrowed; mutable inputs are copied into owned snapshots.

## Checks

```sh
cargo fmt --all --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked
python -m pytest tests
```

Rust unit tests, differential Python/native tests and concurrent-writer tests
cover the accelerated paths. See `benchmarks/README.md` for timing commands.
When changing input ownership or dispatch, compare end-to-end preparation as
well as the native loops, and keep forced inlining to measured hot paths.

The native wheel workflow builds one abi3 wheel each for manylinux2014 x86_64,
macOS arm64 and x86_64, and Windows x86_64, and installs it on CPython
3.10–3.14. It runs for `v*` tags and manual dispatch only; tagged builds attach
the wheels to the GitHub release. It does not publish to a package index.

## Speed

On the repository's illustrative annual fixtures, a warm single-domain
calculation is roughly 3–5× faster than the pure-Python path and a conditioned
basement (two coupled domains) roughly 20–25× faster; cold runs, which include
preparation, gain less. These timings do not measure stock throughput or
prediction accuracy. [Compute efficiency](performance.rst) explains where the
time goes.
