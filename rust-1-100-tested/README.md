# Rust 1.100, tested against 1.99

Sample code for the dataa.dev article [Rust 1.100, Tested Against 1.99: Never Type Fallback, Cargo Dependency Cooldowns and the New Target Layout](https://www.dataa.dev/2026/12/22/rust-1-100-tested-against-1-99-never-type-fallback-cargo-cooldowns-target-layout/).

`lab.sh` runs the same experiments on two toolchains and writes plain-text results:

- `experiments/`: single-file programs for the never type, the never type fallback change, the `Allocator` trait, `DropGuard`, `conjure_zst`, four small library additions and the `Box::map` name collision. `list.tsv` names each file and the edition it is compiled with.
- `cooldown/`: a manifest with AWS SDK crates, resolved with `registry.global-min-publish-age` unset and set to 3, 7, 14 and 30 days, then with the override variable.
- `unused/`: a package with one unused dependency, for the `cargo::unused_dependencies` lint and the target directory layout.

```
rustup toolchain install 1.99.1 1.100.0
./lab.sh out 1.99.1 1.100.0
cat out/summary.txt
```

## What was verified

Run on 24 December 2026 by the workflow `.github/workflows/rust-1-100-tested.yml` on a GitHub-hosted Ubuntu runner (x86_64), with rustc and Cargo 1.99.1 and 1.100.0. The output is on the branch `ci-results-rust-1-100-tested` (run 51613172652, commit c42c19d).

- 6 of 17 experiment runs compile on 1.99.1 and 13 of 17 on 1.100.0.
- Three programs compile on 1.99.1 and fail on 1.100.0: the fallback case with the lint allowed (E0277), and `Box::map` written against a boxed iterator (E0277, E0369). The fallback case without the `allow` fails on both, as a deny-by-default lint on 1.99.1 and as E0277 on 1.100.0.
- Fallback with no trait involved: `()` on 1.99.1 with edition 2021, `!` on 1.100.0 and with edition 2024.
- Cooldown on a 225-package graph: 18, 23 and 39 versions held back at 3, 7 and 14 days; resolution fails at 30 days (ten yanked versions of `pin-project-lite` and one version published 22 days earlier). The override variable applies to one command; the next plain `cargo update` downgraded 12 packages again. Cargo 1.99.1 ignores the setting with a warning.
- `cargo::unused_dependencies` warned for `ryu` only; nothing for the dev-dependency, nothing with `--bin app`; `deny` gives exit code 101.
- Cargo 1.100.0 keeps intermediate files under `target/debug/build/<package>/<hash>/`; there is no `target/debug/deps`.

Not tested: Windows and macOS, `cargo install`, crates without a publish time, anything deployed. The cooldown numbers depend on what crates.io held on the day.

Note: the first workflow run (51612810476) did not contain the two binaries, because the repository `.gitignore` has a `bin/` rule. They now live in `unused/src/cli/`.
