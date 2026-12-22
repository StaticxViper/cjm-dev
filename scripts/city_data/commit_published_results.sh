#!/usr/bin/env bash
# Commit public/city-data/*.json onto the city-data-results branch.
# main is protected, so published results live on their own branch.
set -euo pipefail
BRANCH="city-data-results"
if [ -z "$(ls -A public/city-data 2>/dev/null || true)" ]; then
  echo "Nothing to publish."
  exit 0
fi
WORK="$(mktemp -d)"
cp -R public/city-data/. "$WORK/"
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
if git fetch --depth 1 origin "$BRANCH" 2>/dev/null; then
  git checkout -B "$BRANCH" FETCH_HEAD
else
  git checkout --orphan "$BRANCH"
  git rm -rfq . || true
fi
mkdir -p public/city-data
cp -R "$WORK/." public/city-data/
git add public/city-data
if git diff --cached --quiet; then
  echo "Published city data already up to date."
  exit 0
fi
git commit -qm "Publish city-data results"
git push origin "HEAD:$BRANCH"
