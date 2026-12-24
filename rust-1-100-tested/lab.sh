#!/usr/bin/env bash
# Runs every experiment on each toolchain given on the command line and writes plain-text results.
#   ./lab.sh <output-dir> 1.99.0 1.100.0
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$1"; shift
mkdir -p "$OUT"
SUMMARY="$OUT/summary.tsv"
printf 'experiment\tedition\ttoolchain\tcompile\twarnings\terror_codes\trun_exit\n' > "$SUMMARY"
clean() { sed -e "s#$HERE/##g" -e "s#$WORK/##g" -e 's#/home/[^ ]*/\.cargo/#~/.cargo/#g' -e 's#/root/\.cargo/#~/.cargo/#g'; }
lock_version() { awk -v n="$1" '$0=="name = \""n"\""{getline; gsub(/version = |"/,""); print; exit}' Cargo.lock; }
DIRECT="aws-config aws-sdk-s3 aws-sdk-dynamodb tokio serde_json"

for TC in "$@"; do
  D="$OUT/$TC"; mkdir -p "$D"
  WORK="$(mktemp -d)"
  { rustc "+$TC" -Vv; cargo "+$TC" -V; } > "$D/versions.txt" 2>&1

  # ---- single-file experiments
  while IFS=$'\t' read -r NAME EDITION; do
    [ -z "$NAME" ] && continue
    F="$D/$NAME-$EDITION.txt"; BIN="$WORK/$NAME-$EDITION"
    rustc "+$TC" --edition "$EDITION" -o "$BIN" "$HERE/experiments/$NAME.rs" > "$WORK/cc.txt" 2>&1; CC=$?
    WARN=$(grep -c '^warning' "$WORK/cc.txt" || true)
    CODES=$(grep -o 'error\[E[0-9]*\]' "$WORK/cc.txt" | sort -u | tr -d 'error[]' | paste -sd, -)
    { echo "## rustc +$TC --edition $EDITION $NAME.rs"; echo "compile exit=$CC"; clean < "$WORK/cc.txt" | head -60; } > "$F"
    RUN="-"
    if [ "$CC" -eq 0 ]; then
      "$BIN" > "$WORK/run.txt" 2>&1; RUN=$?
      { echo "## run"; echo "run exit=$RUN"; head -30 "$WORK/run.txt"; } >> "$F"
    fi
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$NAME" "$EDITION" "$TC" "$([ $CC -eq 0 ] && echo ok || echo fail)" "$WARN" "${CODES:--}" "$RUN" >> "$SUMMARY"
  done < "$HERE/experiments/list.tsv"

  # ---- Cargo: dependency cooldown (resolution only, nothing is compiled)
  cp -r "$HERE/cooldown" "$WORK/cooldown"; cd "$WORK/cooldown"
  C="$D/cooldown.txt"; : > "$C"
  resolve() {  # label
    rm -f Cargo.lock
    cargo "+$TC" generate-lockfile > "$WORK/res.txt" 2>&1; RC=$?
    { echo "## $1"; echo "exit=$RC"; grep -v '^ *Locking\|^ *Updating\|^ *Adding' "$WORK/res.txt" | clean | head -25
      echo "lines mentioning publish age: $(grep -ci 'publish' "$WORK/res.txt" || true)"
      grep -i 'publish\|held\|cooldown' "$WORK/res.txt" | clean | head -12
      for n in $DIRECT; do printf '  %-18s %s\n' "$n" "$(lock_version "$n")"; done
      echo "  packages in lock:  $(grep -c '^\[\[package\]\]' Cargo.lock 2>/dev/null || echo 0)"; echo; } >> "$C"
  }
  rm -rf .cargo; resolve "no cooldown"
  NEWEST="$(lock_version aws-sdk-s3)"
  for AGE in "3 days" "30 days" "365 days"; do
    mkdir -p .cargo; printf '[registry]\nglobal-min-publish-age = "%s"\n' "$AGE" > .cargo/config.toml
    resolve "global-min-publish-age = \"$AGE\""
  done
  printf '[registry]\nglobal-min-publish-age = "30 days"\n' > .cargo/config.toml
  rm -f Cargo.lock; cargo "+$TC" generate-lockfile > /dev/null 2>&1
  { echo "## with a 30 day cooldown: cargo update aws-sdk-s3 --precise <newest>"
    cargo "+$TC" update aws-sdk-s3 --precise "$NEWEST" 2>&1 | clean | head -15; echo "exit=${PIPESTATUS[0]}"; echo "  aws-sdk-s3 now $(lock_version aws-sdk-s3)"; echo
    echo "## the same with CARGO_RESOLVER_INCOMPATIBLE_PUBLISH_AGE=allow"
    CARGO_RESOLVER_INCOMPATIBLE_PUBLISH_AGE=allow cargo "+$TC" update aws-sdk-s3 --precise "$NEWEST" 2>&1 | clean | head -15; echo "exit=${PIPESTATUS[0]}"; echo "  aws-sdk-s3 now $(lock_version aws-sdk-s3)"; } >> "$C" 2>&1
  sed -i "s/$NEWEST/<newest>/g" "$C"; echo "newest aws-sdk-s3 at run time: $NEWEST" >> "$C"

  # ---- Cargo: unused dependency lint and target directory layout
  cp -r "$HERE/unused" "$WORK/unused"; cd "$WORK/unused"
  U="$D/unused.txt"
  { echo "## cargo check"; cargo "+$TC" check 2>&1 | grep -v '^ *Compiling\|^ *Checking\|^ *Locking\|^ *Updating\|^ *Adding\|^ *Download' | clean | head -40; echo "exit=${PIPESTATUS[0]}"; echo
    echo "## cargo check --bin app"; touch src/lib.rs; cargo "+$TC" check --bin app 2>&1 | grep -v '^ *Compiling\|^ *Checking' | clean | head -30; echo "exit=${PIPESTATUS[0]}"; echo
    echo "## cargo check --all-targets"; touch src/lib.rs; cargo "+$TC" check --all-targets 2>&1 | grep -v '^ *Compiling\|^ *Checking\|^ *Download' | clean | head -30; echo "exit=${PIPESTATUS[0]}"; echo
    printf '\n[lints.cargo]\nunused_dependencies = "deny"\n' >> Cargo.toml
    echo "## cargo check with [lints.cargo] unused_dependencies = \"deny\""; touch src/lib.rs; cargo "+$TC" check 2>&1 | grep -v '^ *Compiling\|^ *Checking' | clean | head -40; echo "exit=${PIPESTATUS[0]}"; } > "$U" 2>&1
  cargo "+$TC" build > /dev/null 2>&1
  { echo "## directories under target/debug after cargo build (hashes replaced)"
    find target/debug -maxdepth 3 -type d | sed -E 's/-[0-9a-f]{16}/-<hash>/g; s#/[0-9a-f]{16}(/|$)#/<hash>\1#g' | sort -u | head -80
    echo; echo "## files directly under target/debug/deps (first 12, hashes replaced)"
    ls target/debug/deps 2>/dev/null | sed -E 's/-[0-9a-f]{16}/-<hash>/g' | sort -u | head -12; } > "$D/layout.txt" 2>&1
  cd "$HERE"; rm -rf "$WORK"
done
command -v column >/dev/null && column -t -s $'\t' "$SUMMARY" > "$OUT/summary.txt" || cp "$SUMMARY" "$OUT/summary.txt"
