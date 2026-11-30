#!/usr/bin/bash
# salvage.sh LABEL: runs as germos in the unit. Saves the builder's uncommitted work (a diff of tracked files and
# a list of untracked ones) under stage8/out/salvage/LABEL/, which survives the next run's reset. Changes nothing else.
set -u
label=${1:?label}
cd /home/germos/germos || exit 3
dest=stage8/out/salvage/$label
mkdir -p "$dest"
git diff > "$dest/work.diff"
git status --short > "$dest/status.txt"
git ls-files --others --exclude-standard > "$dest/untracked.txt"
echo "saved: $(wc -l < "$dest/work.diff") diff lines, $(wc -l < "$dest/untracked.txt") untracked files"
cat "$dest/status.txt"
