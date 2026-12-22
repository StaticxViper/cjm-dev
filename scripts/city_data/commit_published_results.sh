#!/usr/bin/env bash
# Commit public/city-data/*.json onto the city-data-results branch.
# main is protected, so published results live on their own branch.
# Uses a separate git worktree, so the caller's checkout and git identity are untouched.
set -euo pipefail
BRANCH="city-data-results"
if [ -z "$(ls -A public/city-data 2>/dev/null || true)" ]; then
  echo "Nothing to publish."
  exit 0
fi
WORK="$(mktemp -d)"
cp -R public/city-data/. "$WORK/"
TREE="$(mktemp -d)"
if git ls-remote --exit-code --heads origin "$BRANCH" >/dev/null 2>&1; then
  git fetch -q --depth 1 origin "$BRANCH"
  git worktree add -q --detach "$TREE" FETCH_HEAD
  git -C "$TREE" checkout -q -B "$BRANCH"
else
  if git ls-remote --heads origin "$BRANCH" | grep -q .; then
    echo "Could not check the $BRANCH branch." >&2
    exit 1
  fi
  git worktree add -q --detach "$TREE" HEAD
  git -C "$TREE" checkout -q --orphan "$BRANCH"
  git -C "$TREE" rm -rfq . || true
fi
mkdir -p "$TREE/public/city-data"
cp -R "$WORK/." "$TREE/public/city-data/"
git -C "$TREE" add public/city-data
if git -C "$TREE" diff --cached --quiet; then
  echo "Published city data already up to date."
else
  git -C "$TREE" -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -qm "Publish city-data results"
  git -C "$TREE" push origin "HEAD:$BRANCH"
fi
git worktree remove --force "$TREE"
