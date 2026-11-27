# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Stage 1 tests from PREREG.md. Run with: uv run analysis.py"""
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from concepts import strategy, terms

RNG = np.random.default_rng(20261127)
SHUFFLES = 10_000
P3 = Path("experiments/p3")


def load_cell(folder: Path, protocol2: bool = False) -> list[dict]:
    """Runs of one cell as dicts with model, effort, opener keyword set and opener strategy."""
    runs = []
    for path in sorted(folder.glob("*.json")):
        run = json.loads(path.read_text())
        queries = [t["sql"] for t in run["turns"] if "sql" in t]
        if not queries:
            continue
        runs.append(dict(model=run["model"], effort="medium" if protocol2 else run["effort"],
                         terms=terms(queries[0]), strategy=strategy(queries[0]), sql=queries[0]))
    return runs


def jaccard_matrix(sets: list[set]) -> np.ndarray:
    vocab = {t: i for i, t in enumerate(sorted(set().union(*sets)))}
    m = np.zeros((len(sets), max(len(vocab), 1)))
    for row, s in enumerate(sets):
        m[row, [vocab[t] for t in s]] = 1
    inter = m @ m.T
    size = m.sum(1)
    union = size[:, None] + size[None, :] - inter
    return np.where(union > 0, inter / np.where(union > 0, union, 1), 1.0)


def gap(j: np.ndarray, label: np.ndarray, group: np.ndarray, same_group: bool) -> float:
    """Mean overlap of same-label pairs minus mean overlap of different-label pairs.
    Pairs are restricted to one group (same_group) or to different groups."""
    upper = np.triu(np.ones_like(j, dtype=bool), 1)
    scope = upper & ((group[:, None] == group[None, :]) == same_group)
    same = label[:, None] == label[None, :]
    return j[scope & same].mean() - j[scope & ~same].mean()


def permutation(runs_a: list[dict], runs_b: list[dict], same_group: bool) -> dict:
    """Shuffle the a/b label within model. same_group tests within-model pairs, else between-model pairs.
    Openers without keywords are left out, because two empty sets would count as identical."""
    runs_a, runs_b = [r for r in runs_a if r["terms"]], [r for r in runs_b if r["terms"]]
    runs = runs_a + runs_b
    j = jaccard_matrix([r["terms"] for r in runs])
    label = np.array([0] * len(runs_a) + [1] * len(runs_b))
    models = sorted({r["model"] for r in runs})
    group = np.array([models.index(r["model"]) for r in runs])
    observed = gap(j, label, group, same_group)
    hits = 0
    for _ in range(SHUFFLES):
        shuffled = label.copy()
        for g in range(len(models)):
            index = np.flatnonzero(group == g)
            shuffled[index] = RNG.permutation(shuffled[index])
        hits += gap(j, shuffled, group, same_group) >= observed
    upper = np.triu(np.ones_like(j, dtype=bool), 1)
    scope = upper & ((group[:, None] == group[None, :]) == same_group)
    same = label[:, None] == label[None, :]
    return dict(same_label=float(j[scope & same].mean()), different_label=float(j[scope & ~same].mean()),
                gap=float(observed), p=(hits + 1) / (SHUFFLES + 1), runs=[len(runs_a), len(runs_b)])


def share(runs: list[dict], test) -> dict:
    """Pooled share with a 95% bootstrap interval that resamples runs within model."""
    by_model = defaultdict(list)
    for r in runs:
        by_model[r["model"]].append(float(test(r)))
    values = [np.array(v) for v in by_model.values()]
    boots = [np.concatenate([RNG.choice(v, len(v)) for v in values]).mean() for _ in range(2000)]
    return dict(share=float(np.concatenate(values).mean()), ci=[float(x) for x in np.percentile(boots, [2.5, 97.5])],
                by_model={m: float(np.mean(v)) for m, v in by_model.items()}, runs=len(runs))


def medium(runs: list[dict]) -> list[dict]:
    return [r for r in runs if r["effort"] == "medium" and not r["model"].startswith("agy:")]


def top(runs: list[dict], n: int = 12) -> list:
    tally = Counter(t for r in runs for t in r["terms"])
    return [[t, round(c / len(runs), 2)] for t, c in tally.most_common(n)]


def main() -> None:
    cells = {p.name: load_cell(p) for p in sorted(P3.iterdir()) if p.is_dir()}
    cells["p2"] = load_cell(Path("experiments/baseline"), protocol2=True)
    for r in cells["p2"]:
        r["model"] = ("claude:" if r["model"].startswith("claude:") else "codex:") + r["model"].split(":")[1]
    funny3 = medium(cells["base"])
    funny = funny3 + cells["p2"]
    keyword = lambda r: r["strategy"] == "keyword"
    out = dict(counts={k: len(v) for k, v in cells.items()})
    out["H1_keyword_share"] = {k: share(medium(v) if k != "p2" else v, keyword)
                               for k, v in cells.items() if k != "base"} | {"base_p3": share(funny3, keyword)}
    out["strategies"] = {k: dict(Counter(r["strategy"] for r in v)) for k, v in cells.items()}
    out["top_terms"] = {k: top(v) for k, v in cells.items()}
    out["H1_secondary_fts_vs_plain"] = permutation(funny, medium(cells["plain"]), same_group=True)
    for goal in ("suspicious", "unusual"):
        out[f"H2_within_model_funny_vs_{goal}"] = permutation(funny3, medium(cells[goal]), same_group=True)
        out[f"H2_with_p2_funny_vs_{goal}"] = permutation(funny, medium(cells[goal]), same_group=True)
        out[f"H3_between_model_funny_vs_{goal}"] = permutation(funny, medium(cells[goal]), same_group=False)
    out["H3_between_model_suspicious_vs_unusual"] = permutation(medium(cells["suspicious"]), medium(cells["unusual"]), same_group=False)
    for level in ("low", "high"):
        other = [r for r in cells["base"] if r["effort"] == level]
        out[f"H5_medium_vs_{level}"] = permutation(funny, other, same_group=True)
        out[f"H5_size_{level}"] = float(np.mean([len(r["terms"]) for r in other]))
    out["H5_size_medium"] = float(np.mean([len(r["terms"]) for r in funny]))
    out["H5_size_by_model"] = {
        m: {level: round(float(np.mean([len(r["terms"]) for r in cells["base"] + cells["p2"]
                                         if r["model"] == m and r["effort"] == level])), 1)
            for level in ("low", "medium", "high")}
        for m in sorted({r["model"] for r in funny})}
    agy = [dict(r, model=r["model"].replace("agy:", "claude:")) for r in cells["base"] if r["model"].startswith("agy:")]
    native = [r for r in funny if r["model"] in {a["model"] for a in agy}]
    out["H7_harness"] = permutation(native, agy, same_group=True)
    out["H7_size"] = dict(native=float(np.mean([len(r["terms"]) for r in native])),
                          agy=float(np.mean([len(r["terms"]) for r in agy])))
    (P3 / "stage1.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "top_terms"}, indent=1))
    for cell, terms_ in out["top_terms"].items():
        print(cell, ", ".join(f"{t} {s}" for t, s in terms_))


if __name__ == "__main__":
    main()
