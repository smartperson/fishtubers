#!/usr/bin/env bash
# Refresh stream data and push it to GitHub Pages. Run by cron daily.
set -euo pipefail
cd "$(dirname "$0")"
echo "=== $(date -Is) ==="
python3 fetch.py --days 180 > /dev/null
./tools/render-og.sh
git add docs
if git diff --cached --quiet; then
  echo "no changes"
else
  git commit -q -m "Refresh stream data $(date +%F)"
  git push -q
  echo "pushed"
fi
