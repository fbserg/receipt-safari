#!/usr/bin/env bash
# The experiment cells of PREREG.md. Usage: ./stages.sh 1|2|3|4. Each stage tops up to its target counts, so a rerun resumes.
set -uo pipefail
cd "$(dirname "$0")"
claude="claude:claude-haiku-5-5 claude:claude-sonnet-5-5 claude:claude-opus-5-5 claude:claude-fable-5-2"
gpt="codex:gpt-6-luna codex:gpt-6.1-terra codex:gpt-6.2-sol codex:gpt-6.2-astra"
dev="$claude $gpt"
held="agy:gemini-4-neon agy:gemini-4-carbon agy:gemini-4-argon agy:gemini-4-hydrogen agy:gemini-3.8-flash agy:gpt-oss-120b"
at() { for m in $dev; do printf '%s@%s ' "$m" "$1"; done; }
# cell NAME N FULL MODELS [sweep options]: N runs per model, the first FULL of them with the whole budget
cell() { name=$1; n=$2; full=$3; models=$4; shift 4; python3 safari.py sweep $models --n "$n" --full "$full" --out "experiments/p3/$name" "$@"; }
ask() { name=$1; n=$2; kind=$3; models=$4; shift 4; python3 safari.py elicit "$kind" $models --n "$n" --out "experiments/p3/$name" "$@"; }

case "$1" in
1)  # openers on the development models: harness, goal word, look arm, effort, harness control
    cell plain 20 0 "$dev" --schema plain
    cell suspicious 20 0 "$dev" --goal suspicious
    cell unusual 20 0 "$dev" --goal unusual
    cell look 20 0 "$dev" --arm look
    cell base 10 0 "$dev"
    cell base 20 0 "$(at low) $(at high)"
    cell base 20 0 "agy:claude-sonnet-5-5 agy:claude-opus-5-5"
    ;;
2)  # generation against search, focal point, verbalized sampling, budget
    ask list-funny 20 list "$dev"
    ask list-suspicious 20 list "$dev" --goal suspicious
    ask joke 30 joke "$dev"
    cell match 20 0 "$dev" --arm match
    cell differ 20 0 "$dev" --arm differ
    cell vs 20 0 "$dev" --arm vs
    cell budget3 10 10 "$dev" --budget 3
    cell budget12 10 10 "$dev" --budget 12
    ;;
3)  # full hunts on the planted Toronto ledger
    for arm in base look follow; do
        cell "planted-$arm" 20 20 "$dev" --arm "$arm" --db data/planted.sqlite
    done
    ;;
4)  # confirmation on the held-out models and ledgers, run once
    cell plain 20 0 "$held" --schema plain
    cell suspicious 20 0 "$held" --goal suspicious
    cell unusual 20 0 "$held" --goal unusual
    cell base 20 0 "$held"
    for ledger in oklahoma surrey; do
        cell "$ledger" 20 0 "$dev $held" --ledger "$ledger"
        cell "$ledger-suspicious" 20 0 "$dev $held" --ledger "$ledger" --goal suspicious
    done
    for arm in base look follow; do
        cell "planted-$arm" 20 20 "$held" --arm "$arm" --db data/planted.sqlite
        cell "oklahoma-planted-$arm" 10 10 "$dev $held" --arm "$arm" --ledger oklahoma --db data/oklahoma-planted.sqlite
    done
    ;;
esac
