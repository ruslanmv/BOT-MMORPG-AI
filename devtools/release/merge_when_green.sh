#!/bin/bash
# merge PR $1 into ultimate only when every check, INCLUDING "Rust unit tests (Windows)" when the PR touches src-tauri, has finished and none failed
R=repos/ruslanmv/BOT-MMORPG-AI; N=$1
needs_rust=$(gh api "$R/pulls/$N/files?per_page=100" --jq '[.[].filename | select(startswith("src-tauri/"))] | length')
for i in $(seq 120); do
  SHA=$(gh api $R/pulls/$N --jq .head.sha)
  o=$(gh api "$R/commits/$SHA/check-runs?per_page=100" --jq '.check_runs[] | "\(.name): \(.status) \(.conclusion)"' | sort)
  if [ "$(echo "$o" | grep -c "^Tests (")" -ge 6 -o "$(echo "$o" | grep -c ": completed failure")" -gt 0 ] && ! echo "$o" | grep -qE "in_progress|queued"; then
    if [ "$needs_rust" = "0" ] || echo "$o" | grep -q "Rust unit tests (Windows): completed"; then break; fi
  fi
  sleep 30
done
echo "$o" | grep -v "completed success"
if [ "$(echo "$o" | grep -c "^Tests (.*completed success")" -lt 6 ]; then echo "NOT MERGED #$N: the tests did not all pass"; exit 1; fi
if echo "$o" | grep -qE "failure|in_progress|queued|cancelled|timed_out"; then echo "NOT MERGED #$N"; exit 1; fi
gh api -X PUT $R/pulls/$N/merge -f merge_method=merge --jq '"PR '$N' merged \(.merged)"'
