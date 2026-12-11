#!/usr/bin/env bash
# Creates or updates the asset repo from repo_template/, with the CitizenOps core vendored in .citizenops/.
# Uses the gh login of the repo owner without switching the active gh account.
#   scripts/seed_repo.sh [owner/repo] [workspace host]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO="${1:-$(sed -n 's/^  repo: *//p' "$ROOT/src/citizenops.yml")}"
HOST="${2:?workspace host, e.g. https://<workspace>.cloud.databricks.com}"
COMPANY="$(sed -n 's/^company: *//p' "$ROOT/src/citizenops.yml")"
OWNER="${REPO%%/*}"
GH_TOKEN="$(gh auth token --user "$OWNER")"
export GH_TOKEN
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

if ! gh repo view "$REPO" >/dev/null 2>&1; then
  gh repo create "$REPO" --private --description "$COMPANY business-built data products, versioned by CitizenOps" >/dev/null
  echo "created $REPO"
fi

git clone -q "https://x-access-token:${GH_TOKEN}@github.com/${REPO}.git" "$WORK/repo"
cd "$WORK/repo"
git checkout -q -B main
rsync -a "$ROOT/repo_template/" ./
rm -rf .citizenops && mkdir -p .citizenops
rsync -a --exclude '__pycache__' "$ROOT/src/citizenops" .citizenops/
cp "$ROOT/src/requirements.txt" .citizenops/requirements.txt
cp "$ROOT/src/citizenops.yml" citizenops.yml
for d in metric_views genie_spaces dashboards; do mkdir -p "assets/$d"; [ -n "$(ls -A "assets/$d")" ] || touch "assets/$d/.gitkeep"; done

LOGIN="$(gh api user --jq .login)"; UID_="$(gh api user --jq .id)"
sed -i '' "1s/.*/# ${COMPANY} · business-built data products/" README.md 2>/dev/null || sed -i "1s/.*/# ${COMPANY} · business-built data products/" README.md
git add -A
if git diff --cached --quiet; then
  echo "nothing to update"
else
  git -c user.name="$LOGIN" -c user.email="${UID_}+${LOGIN}@users.noreply.github.com" commit -q -m "CitizenOps setup: workflows, core and installation settings"
  git push -q origin main
  echo "pushed $(git rev-parse --short HEAD)"
fi

gh variable set DATABRICKS_HOST --repo "$REPO" --body "$HOST" >/dev/null
for env in staging production; do gh api -X PUT "repos/$REPO/environments/$env" >/dev/null; done
echo "https://github.com/$REPO"
