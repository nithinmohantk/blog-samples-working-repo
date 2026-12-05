#!/usr/bin/env bash
# Builds the kubelet from the pull request that removes the cgroupDriver fallback
# (kubernetes/kubernetes#136731, not merged at v1.38.0-rc.0) and prints the path of the binary.
# Needs Go, make and about ten minutes.
#   ./pr-kubelet.sh <work-dir> [pull-request-number]
set -euo pipefail
work="${1:?usage: pr-kubelet.sh <work-dir> [pr]}"
pr="${2:-136731}"
mkdir -p "$work" && cd "$work"
if [ ! -d kubernetes/.git ]; then
  git init -q kubernetes
  git -C kubernetes remote add origin https://github.com/kubernetes/kubernetes.git
fi
cd kubernetes
git fetch -q --depth 1 origin "pull/${pr}/head"
git checkout -q FETCH_HEAD
git log -1 --format='pull request %H%nauthor date %ad%nsubject %s' --date=short > "$work/pr-head.txt"
echo "pull request number ${pr}" >> "$work/pr-head.txt"
make WHAT=cmd/kubelet > "$work/build.log" 2>&1
bin="$(find _output -type f -name kubelet -perm -u+x | head -1)"
"$bin" --version >> "$work/pr-head.txt"
echo "$PWD/$bin"
