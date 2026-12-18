#!/usr/bin/env bash
# The pull requests merged since the previous build, as markdown for the release notes (and for CHANGELOG.md).
#   tools/release_notes.sh <owner/repo> <commit of the previous build, or empty> <commit of this build>
# A pull request counts when its merge commit or its last commit is in previous..this. That also finds the ones merged by
# fast-forward or through another branch, whose number is in no commit message.
# Read-only (gh api). It never fails: when the list cannot be read it says so in one line, so a release is never stopped
# by its notes.
set -u
REPO=$1 PREV=${2:-} HEAD=$3
if [ -z "$PREV" ]; then echo "Changes since the previous build: not known (first build on this channel)."; exit 0; fi
if [ "$PREV" = "$HEAD" ]; then echo "Same commit as the previous build."; exit 0; fi
LINK="https://github.com/$REPO/compare/${PREV:0:12}...${HEAD:0:12}"
unreadable() { echo "Changes since the previous build (${PREV:0:7}): could not be read. All changes: $LINK"; exit 0; }

# every commit in previous..this (100 a page)
SHAS="" TOTAL=""
for page in 1 2 3 4 5; do
  OUT=$(gh api "repos/$REPO/compare/$PREV...$HEAD?per_page=100&page=$page" --jq '"total \(.total_commits)", (.commits[].sha)' 2>/dev/null) || unreadable
  [ -n "$TOTAL" ] || TOTAL=$(printf '%s\n' "$OUT" | sed -n 's/^total //p')
  PAGE=$(printf '%s\n' "$OUT" | grep -v '^total ')
  [ -n "$PAGE" ] || break
  SHAS+="$PAGE"$'\n'
  [ "$(printf '%s\n' "$PAGE" | wc -l)" -ge 100 ] || break
done
READ=$(printf '%s' "$SHAS" | grep -c .)

# merged pull requests, most recently updated first (the ones merged in this range are among them); listed newest number first
PRS=""
for page in 1 2 3; do
  OUT=$(gh api "repos/$REPO/pulls?state=closed&sort=updated&direction=desc&per_page=100&page=$page" \
    --jq '.[] | [.merged_at // "-", (.number | tostring), .merge_commit_sha // "-", .head.sha, .title] | @tsv' 2>/dev/null) || unreadable
  [ -n "$OUT" ] || break
  PRS+="$OUT"$'\n'
  [ "$(printf '%s\n' "$OUT" | wc -l)" -ge 100 ] || break
done
IN=$(printf '%s' "$PRS" | awk -F'\t' 'NR == FNR { if ($1 != "") inrange[$1] = 1; next }
  $1 != "-" && (($3 in inrange) || ($4 in inrange))' <(printf '%s' "$SHAS") - | sort -t$'\t' -k2,2nr)

if [ -z "$IN" ]; then
  echo "No pull request merged since the previous build (${PREV:0:7}). All changes: $LINK"
else
  echo "Pull requests merged since the previous build (${PREV:0:7}):"
  printf '%s\n' "$IN" | head -n 50 | awk -F'\t' -v r="$REPO" '{ print "- " r "#" $2 " " $5 }'
  MORE=$(( $(printf '%s\n' "$IN" | wc -l) - 50 ))
  [ "$MORE" -le 0 ] || echo "- ... and $MORE more"
  echo
  echo "All changes: $LINK"
fi
if [ -n "$TOTAL" ] && [ "$TOTAL" -gt "$READ" ]; then echo "(only $READ of the $TOTAL commits were read)"; fi
exit 0
