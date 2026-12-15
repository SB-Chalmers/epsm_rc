# Continuous integration

Pull requests into `dev` or `main` run the Python 3.13 `ci` job and a separate
Rust kernel job. The Python job exercises standalone thermal balances, physics,
heat pumps and native differential, dispatch and concurrency regressions, then
builds a wheel. The Rust job runs `cargo fmt --all --check`,
`cargo clippy --locked --all-targets -- -D warnings` and `cargo test --locked`.
The executable commands are in [.github/workflows/ci.yml](../.github/workflows/ci.yml).
These development checks do not certify the entire EPSM ecosystem.

The same pull requests run the ASHRAE 140 job
([.github/workflows/ashrae140.yml](../.github/workflows/ashrae140.yml), called
from `ci.yml`). It installs Core and Data, downloads the Denver TMY3 weather and
runs the 26 Standard 140 thermal fabric cases on both thermal models without
EnergyPlus, failing when either misses an acceptance criterion.
After a push to `dev` or `main` that touches the solver or the benchmark, the
same workflow runs on its own; its status on `dev` is the README badge.

The Python job builds the release wheel once and tests that installed wheel, so
the native extension is not compiled twice. Both jobs cache Cargo dependencies.
Pull requests that change only Markdown, `docs/` or the licence skip both
workflows; documentation builds belong to the release verification workflow.

[Release](../.github/workflows/release.yml) runs only for `v*` tags
and manual dispatch, because pull requests already test a Linux wheel and macOS
runner minutes are billed at ten times the Linux rate. Dispatch it by hand before
tagging when native code changed. It builds one stable-ABI (`abi3`) wheel per
platform, Linux x86_64 (manylinux2014), macOS arm64, macOS x86_64 and Windows
x86_64, and installs each on CPython 3.10 to 3.14.
Each interpreter checks package metadata, runs the offline example and exercises
native and standalone APIs without Core or Data. Wheels are retained as workflow
artifacts, and tagged builds attach them to the release. The same workflow
builds the sdist and checks it with `twine check --strict`. For a `v*` tag it also
checks that the tag names the package version and publishes the four wheels and
the sdist to PyPI by trusted publishing, in the GitHub environment `pypi`, with no
stored token. A manual run builds and tests but never publishes.

Run **Release verification** explicitly before tagging or publishing a release,
and when a change needs the full engine, database, browser or installed-package
checks. Select one exact dependency cohort and keep that selection through the
release; do not use labels to change the tested dependencies. A merge or branch
synchronization does not publish a release or dispatch another full suite.

Do not retry dependency conflicts or missing credentials unchanged. Fix their
cause, then rerun only the affected checks. Preserve failing evidence.

See the [shared branch and CI policy](https://github.com/SB-Chalmers/epsm_development/blob/main/docs/branches-and-releases.md).

The validation suite that loads strict EPW weather through Core/Data remains in
the full [release workflow](../.github/workflows/tests.yml), using the shared
compatibility manifest to select coordinated dependencies. It builds and tests
an installed wheel with required EnergyPlus and hplib, and retains documentation,
notebook and released-output comparisons. The source build uses maturin and
requires a Rust toolchain; native wheel checks complement this release gate.
