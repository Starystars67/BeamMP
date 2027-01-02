#!/usr/bin/env bash
# Prints the commit to compare HEAD with. Reads EVENT, REF and BEFORE from the environment.
set -euo pipefail

has() { git cat-file -e "$1^{commit}" 2>/dev/null; }
use() { echo "Comparing with $(git log -1 --format='%h %s' "$1") ($2)" >&2; git rev-parse "$1"; exit 0; }
last_commit_only() { echo "::warning::$1; only the last commit is checked" >&2; use HEAD^1 "parent"; }

# On a PR, HEAD is GitHub's merge commit, so HEAD^1 is the exact base it was merged with.
[ "$EVENT" = pull_request ] && use HEAD^1 "PR base"

# Any other branch: everything it has that development does not, however it was pushed.
if [ "$REF" != refs/heads/development ]; then
  base=$(git merge-base origin/development HEAD) || last_commit_only "no common history with development"
  use "$base" "merge base with development"
fi

# development itself: the tip before this push, which a force-push removes from the clone.
if [[ "$BEFORE" =~ [^0] ]]; then
  has "$BEFORE" || git fetch --quiet --no-tags origin "$BEFORE" >&2 || true
  has "$BEFORE" && use "$BEFORE" "previous tip"
fi
last_commit_only "the previous tip of development is not available"
