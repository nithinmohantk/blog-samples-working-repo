# Rust 1.100, tested against 1.99

Sample code for a dataa.dev article (article pending).

`lab.sh` runs the same experiments on two toolchains and writes plain-text results:

- `experiments/`: single-file programs for the never type, the never type fallback change, the `Allocator` trait, `DropGuard`, `conjure_zst` and four small library additions.
- `cooldown/`: a manifest with AWS SDK crates, resolved with and without `registry.global-min-publish-age`.
- `unused/`: a package with one unused dependency, for the `cargo::unused_dependencies` lint and the target directory layout.

```
rustup toolchain install 1.99.1 1.100.0
./lab.sh out 1.99.1 1.100.0
cat out/summary.txt
```

The workflow `.github/workflows/rust-1-100-tested.yml` runs it on a GitHub-hosted runner and publishes the output to the branch `ci-results-rust-1-100-tested`.
