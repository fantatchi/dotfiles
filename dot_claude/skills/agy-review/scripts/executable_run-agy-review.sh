#!/usr/bin/env bash
# Usage: run-agy-review.sh [--company-approved] <repo> <base-ref> <head-ref> [context-file]
# Exports <head-ref> to a throwaway folder, puts the diff (and optional PR/Issue text) in .review/,
# and runs agy headless with writes, commands, URLs and MCP denied. Prints agy's JSON envelope.
# Company repositories stop with exit 4 unless --company-approved is given (the user said yes to this send).
set -euo pipefail

company_approved=0
if [ "${1:-}" = "--company-approved" ]; then company_approved=1; shift; fi

repo=${1:?repo}; base=${2:?base ref}; head=${3:?head ref}; context=${4:-}
skill_dir=$(cd "$(dirname "$0")/.." && pwd)
model=${AGY_REVIEW_MODEL:-gemini-4-neon-high}

# Checked before anything is exported. Any remote counts, not only origin.
remotes=$(git -C "$repo" remote -v)
if [ "$company_approved" -ne 1 ] && grep -qiE '[:/](ks-kentem|kentem-[^/@]+)/' <<< "$remotes"; then
  echo "agy-review: company repository. Nothing was sent. Ask the user first, then pass --company-approved." >&2
  exit 4
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/agy-review.XXXXXX")
cleanup() { rm -rf -- "$work"; }
trap cleanup EXIT

mkdir -p "$work/src/.review"
git -C "$repo" archive "$head" | tar -x -C "$work/src"
# Repository-local agent config (hooks, MCP, plugins) could be loaded automatically: drop it.
rm -rf -- "$work/src/.agents"
git -C "$repo" diff "$base...$head" > "$work/src/.review/diff.patch"
if [ ! -s "$work/src/.review/diff.patch" ]; then
  echo "agy-review: empty diff for $base...$head" >&2
  exit 3
fi
if [ -n "$context" ]; then cp -- "$context" "$work/src/.review/context.md"; fi

settings='{"permissions":{"deny":["write_file(*)","command(*)","read_url(*)","execute_url(*)","download_url(*)","mcp(*)"]}}'

cd "$work/src"
set +e
agy -p "$(cat "$skill_dir/prompt.md")" \
  --model "$model" \
  --settings "$settings" \
  --output-format json \
  --json-schema "$skill_dir/schema.json" \
  --print-timeout 900s \
  > "$work/out.json" 2> "$work/err.log"
rc=$?
set -e

if [ -s "$work/err.log" ]; then
  echo "--- agy stderr ---" >&2
  head -c 2000 "$work/err.log" >&2
fi
cat "$work/out.json"
status=$(sed -n 's/.*"status":"\([A-Z_]*\)".*/\1/p' "$work/out.json" | head -1)
if [ "$rc" -ne 0 ] || [ "$status" != "SUCCESS" ]; then
  echo "agy-review: agy exited $rc with status '${status:-unknown}'" >&2
  exit 1
fi
