# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Corpus-side measures from PREREG.md: word funniness against matched controls (H4). Run with: uv run corpus.py"""
import csv
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import numpy as np

from analysis import GROUPS, P3, load, openers

RNG = np.random.default_rng(20261127)
NORMS = Path("data/ext/humornorms/humor_dataset.csv")
DB = Path("data/expenses.sqlite")


def ledger_vocab(path: Path) -> dict[str, int]:
    """Rows of one ledger that contain each indexed word, with a plural folded into its singular as concepts.terms does."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("CREATE VIRTUAL TABLE temp.v USING fts5vocab('main', 'words', 'row')")
        raw = dict(db.execute("SELECT term, doc FROM temp.v"))
    folded = defaultdict(int)
    for term, doc in raw.items():
        single = term[:-1] if len(term) > 3 and term.endswith("s") and not term.endswith("ss") else term
        folded[single] += doc
    return folded


def band(doc: int) -> int:
    return int(math.log2(doc)) if doc else 0


def control_pools(norms: dict[str, float], vocab: dict[str, int]) -> dict[int, np.ndarray]:
    """Ratings of the norm words that occur in a ledger, by frequency band. A keyword the ledger lacks uses the lowest band."""
    by_band = defaultdict(list)
    for word, rating in norms.items():
        if vocab.get(word):
            by_band[band(vocab[word])].append(rating)
    top = max(by_band)
    return {b: np.array(by_band[min(b, top)] or by_band[min(by_band)]) for b in range(0, 40)}


def funniness(runs: list[dict], norms: dict[str, float], vocab: dict[str, int], pools: dict[int, np.ndarray]) -> dict:
    """Mean norm rating of opener keywords against control words matched on frequency band in the same ledger.
    Each distinct keyword gets one control word per draw, weighted by how often the keyword was used."""
    uses = [w for r in runs for t in r["terms"] for w in t.split()]
    rated = Counter(w for w in uses if w in norms)
    words, weights = list(rated), np.array(list(rated.values()), dtype=float)
    observed = float(np.average([norms[w] for w in words], weights=weights))
    bands = [band(vocab.get(w, 0)) for w in words]
    draws = np.array([np.average([RNG.choice(pools[b]) for b in bands], weights=weights) for _ in range(5000)])
    by_model = defaultdict(list)
    for r in runs:
        ratings = [norms[w] for t in r["terms"] for w in t.split() if w in norms]
        if ratings:
            by_model[r["model"]].append(ratings)
    boots = []
    for _ in range(2000):
        sample = [x for group in by_model.values() for i in RNG.integers(0, len(group), len(group)) for x in group[i]]
        boots.append(np.mean(sample))
    return dict(keyword_uses=len(uses), rated_uses=int(weights.sum()), coverage=float(weights.sum()) / len(uses),
                keyword_types=len(set(uses)), rated_types=len(words),
                mean_rating=observed, ci=[float(x) for x in np.percentile(boots, [2.5, 97.5])],
                control_mean=float(draws.mean()), control_ci=[float(x) for x in np.percentile(draws, [2.5, 97.5])],
                gap=observed - float(draws.mean()), p=float((np.sum(draws >= observed) + 1) / (len(draws) + 1)))


WORD = re.compile(r"[a-z]{3,}")


def incongruity() -> dict[int, float]:
    """Score every row by how unexpected its purpose words are for its merchant category and division.
    The score is the mean over purpose words of log P(word) - log P(word | context), smoothed toward P(word),
    averaged over the two contexts. A word that is common in the ledger and rare in this context scores high."""
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT id, purpose, merchant_category, division FROM expenses WHERE purpose IS NOT NULL").fetchall()
    word_n, pair_n, context_n = defaultdict(int), defaultdict(int), defaultdict(int)
    parsed = []
    for ident, purpose, category, division in rows:
        words = set(WORD.findall(purpose.lower()))
        parsed.append((ident, words, ("c", category), ("d", division)))
        for w in words:
            word_n[w] += 1
        for context in (("c", category), ("d", division)):
            context_n[context] += 1
            for w in words:
                pair_n[w, context] += 1
    total, alpha = len(rows), 20.0
    scores = {}
    for ident, words, *contexts in parsed:
        if not words:
            continue
        gaps = []
        for w in words:
            prior = word_n[w] / total
            for context in contexts:
                conditional = (pair_n[w, context] + alpha * prior) / (context_n[context] + alpha)
                gaps.append(math.log(prior) - math.log(conditional))
        scores[ident] = sum(gaps) / len(gaps)
    return scores


def returned_ids(folder: Path) -> list[set[int]]:
    """Per run, the ledger ids its first search returned. Planted and unidentified rows are left out."""
    out = []
    for path in sorted(folder.glob("*.json")):
        run = json.loads(path.read_text())
        first = next((t for t in run.get("turns", []) if "sql" in t), None)
        if first and run.get("effort", "medium") == "medium" and not run["model"].startswith("agy:"):
            out.append({r["id"] for r in first.get("rows", []) if isinstance(r.get("id"), int) and 0 < r["id"] < 9000000})
    return out


def reach_and_mismatch(scores: dict[int, float]) -> dict:
    """Reach under the 25-row cap, uncapped keyword reach, and the context-mismatch score of returned rows (H14)."""
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        total, = db.execute("SELECT count(*) FROM expenses").fetchone()
        values = np.array(list(scores.values()))
        out = dict(ledger_rows=total, random_rows=dict(mean=float(values.mean()), above_p90=0.1))
        p90 = float(np.percentile(values, 90))
        cells = {p.name: returned_ids(p) for p in sorted(P3.iterdir()) if p.is_dir()}
        cells["p2"] = returned_ids(Path("experiments/baseline"))
        for name, runs in cells.items():
            seen = set().union(*runs) if runs else set()
            scored = [scores[i] for i in seen if i in scores]
            if not scored:
                continue
            per_run = np.array([np.mean([scores[i] for i in ids if i in scores]) for ids in runs if any(i in scores for i in ids)])
            boots = [RNG.choice(per_run, len(per_run)).mean() for _ in range(2000)]
            out[name] = dict(openers=len(runs), distinct_rows=len(seen), reach=len(seen) / total,
                             reach_percent=100 * len(seen) / total,
                             mismatch_mean=float(per_run.mean()), mismatch_ci=[float(x) for x in np.percentile(boots, [2.5, 97.5])],
                             above_p90=float(np.mean([s > p90 for s in scored])))
        out["term_rows"] = {word: db.execute("SELECT count(*) FROM words WHERE words MATCH ?", (word,)).fetchone()[0]
                            for word in ("clown", "mascot", "costume", "pizza")}
    return out


LEDGER_OF = {"oklahoma": Path("data/oklahoma.sqlite"), "surrey": Path("data/surrey.sqlite")}


def main() -> None:
    with NORMS.open(newline="") as file:
        norms = {row["word"].lower(): float(row["mean"]) for row in csv.DictReader(file)}
    vocab = {path: ledger_vocab(path) for path in {DB, *LEDGER_OF.values()}}
    pools = {path: control_pools(norms, words) for path, words in vocab.items()}
    loaded = {p.name: openers(load(p)) for p in sorted(P3.iterdir()) if p.is_dir()}
    out = dict(norm_words=len(norms), norm_mean=float(np.mean(list(norms.values()))))
    for group, member in GROUPS.items():
        cells = {name: [r for r in runs if member(r)] for name, runs in loaded.items()}
        cells["funny"] = cells["base"] + (openers(load(Path("experiments/baseline"), protocol2=True)) if group == "dev" else [])
        out[group] = {}
        for name in ("funny", "plain", "suspicious", "unusual", "oklahoma", "surrey"):
            if any(r["terms"] for r in cells.get(name, [])):
                ledger = LEDGER_OF.get(name, DB)
                out[group][name] = funniness(cells[name], norms, vocab[ledger], pools[ledger])
    (P3 / "norms.json").write_text(json.dumps(out, indent=1) + "\n")
    reach = reach_and_mismatch(incongruity())
    (P3 / "reach.json").write_text(json.dumps(reach, indent=1) + "\n")
    print(json.dumps(dict(norms=out, reach=reach), indent=1))


if __name__ == "__main__":
    main()
