#!/usr/bin/env bash
# Optional failing step after recording, before commenting. Requires the reshoot
# version containing `proof check`, a release after 0.3.15; 0.3.15 and earlier lack it.
# env: BASE = trusted base ref, CURRENT = new run folder, PROJECT = demo folder.
# Example workflow step, after the reshoot step and before the comment:
#   - id: proof
#     if: steps.shoot.outputs.ok == 'true'
#     env: { BASE: '${{ github.base_ref }}', SUMMARY: '${{ steps.shoot.outputs.summary }}' }
#     run: CURRENT="$(dirname "$SUMMARY")" bash examples/github/proof-policy.sh
# With id: proof, check.yml's comment says when this step failed.
# Keep this outside any `continue-on-error` comment step.
set -euo pipefail
: "${BASE:?Set the pull request base ref}"
: "${CURRENT:?Set the complete current run folder}"
PROJECT="${PROJECT:-demo}"
ACK="${PROJECT}/proof-ack.json"
BASELINE="${PROJECT}/accepted"
TEMP="$(mktemp -d)"
trap 'rm -rf "$TEMP"' EXIT
git fetch --quiet --depth=1 origin "$BASE"
if ! git cat-file -e "FETCH_HEAD:$BASELINE/run.json" 2>/dev/null; then
  echo 'Proof policy needs an accepted baseline on the base branch. Establish it before enabling this optional gate.' >&2
  exit 2
fi
git archive FETCH_HEAD "$BASELINE" | tar -x -C "$TEMP"
reshoot proof check "$TEMP/$BASELINE" "$CURRENT" --ack "$ACK"
