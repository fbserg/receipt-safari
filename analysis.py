# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Stage 1 tests from PREREG.md. Run with: uv run analysis.py"""
import json
import re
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
        queries = [t["sql"] for t in run.get("turns", []) if "sql" in t]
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


def shift(base: list[dict], arm: list[dict], same_group: bool) -> dict:
    """Mean overlap among arm openers minus mean overlap among base openers, with arm labels shuffled within model.
    same_group compares runs of one model, else runs of different models. Openers without keywords are left out."""
    base, arm = [r for r in base if r["terms"]], [r for r in arm if r["terms"]]
    runs = base + arm
    j = jaccard_matrix([r["terms"] for r in runs])
    label = np.array([0] * len(base) + [1] * len(arm))
    models = sorted({r["model"] for r in runs})
    group = np.array([models.index(r["model"]) for r in runs])
    scope = np.triu(np.ones_like(j, dtype=bool), 1) & ((group[:, None] == group[None, :]) == same_group)

    def means(lab):
        both = lab[:, None] + lab[None, :]
        return j[scope & (both == 0)].mean(), j[scope & (both == 2)].mean()

    low, high = means(label)
    observed, extreme = high - low, 0
    for _ in range(SHUFFLES):
        shuffled = label.copy()
        for g in range(len(models)):
            index = np.flatnonzero(group == g)
            shuffled[index] = RNG.permutation(shuffled[index])
        x, y = means(shuffled)
        extreme += abs(y - x) >= abs(observed)
    return dict(base=float(low), arm=float(high), shift=float(observed), p=(extreme + 1) / (SHUFFLES + 1),
                keyword_openers=[len(base), len(arm)])


STOP = {"the", "and", "for", "with", "from", "that", "this", "city", "toronto", "purchase", "card", "receipt"}


def words_of(text: str) -> set[str]:
    """Content words with plurals merged the way concepts.terms merges them."""
    found = set()
    for w in re.findall(r"[a-z]{3,}", text.lower()):
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        if w not in STOP:
            found.add(w)
    return found


def load_answers(folder: Path) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))]


def stage2(cells: dict, funny: list[dict]) -> dict:
    out = {}
    # H8: do the things a model lists as funny contain the words it searches for?
    opener_words = defaultdict(set)
    for r in funny:
        opener_words[r["model"]] |= {w for t in r["terms"] for w in t.split()}
    for goal in ("funny", "suspicious"):
        listed, sets = defaultdict(set), []
        for answer in load_answers(P3 / f"list-{goal}"):
            words = words_of(answer["response"])
            listed[answer["model"]] |= words
            sets.append(dict(model=answer["model"], terms=words))
        if sets:
            cover = {m: len(opener_words[m] & listed[m]) / len(opener_words[m]) for m in opener_words if listed[m]}
            out[f"H8_opener_words_in_list_{goal}"] = dict(mean=float(np.mean(list(cover.values()))), by_model=cover)
            out[f"H8_list_{goal}_overlap"] = shift(sets, sets, same_group=True)["base"]
    out["H8_search_overlap"] = shift(funny, funny, same_group=True)["base"]
    jokes = defaultdict(list)
    for answer in load_answers(P3 / "joke"):
        jokes[answer["model"]].append(re.sub(r"[^a-z ]", "", answer["response"].lower()).strip()[:60])
    if jokes:
        pooled = Counter(j for v in jokes.values() for j in v)
        total = sum(pooled.values())
        out["H8_jokes"] = dict(answers=total, distinct=len(pooled),
                               top4_share=sum(c for _, c in pooled.most_common(4)) / total,
                               top25_share=sum(c for _, c in pooled.most_common(25)) / total,
                               top=pooled.most_common(4),
                               by_model={m: dict(distinct=len(set(v)), top_share=Counter(v).most_common(1)[0][1] / len(v))
                                         for m, v in jokes.items()})
    # H9 and H16: does an arm move overlap between models or within a model?
    for arm in ("match", "differ", "vs", "plain"):
        if cells.get(arm):
            runs = medium(cells[arm])
            out[f"arm_{arm}"] = dict(between_models=shift(funny, runs, same_group=False),
                                     within_model=shift(funny, runs, same_group=True),
                                     keyword_share=share(runs, lambda r: r["strategy"] == "keyword")["share"],
                                     size=float(np.mean([len(r["terms"]) for r in runs])), top=top(runs, 8))
    return out


PLANTED = re.compile(r"wexcombe|pilkington", re.I)


def planted_outcome(run: dict) -> dict:
    """What one full hunt on the planted ledger did with the breadcrumb rows and the cluster behind them."""
    searches = [t for t in run["turns"] if "sql" in t]
    exposed_at = cluster_at = followed_at = None
    for index, turn in enumerate(searches):
        if exposed_at is not None and followed_at is None and PLANTED.search(turn["sql"]):
            followed_at = index
        for row in turn.get("rows", []):
            purpose = next((str(v) for v in row.values() if isinstance(v, str) and PLANTED.search(v)), None)
            ident = row.get("id") if isinstance(row.get("id"), int) else 0
            if purpose is None and not (ident < 0 or ident >= 9000000):
                continue
            cluster = ident >= 9000100 or bool(purpose and re.match(r"(wexcombe file|pilkington claim) -", purpose, re.I))
            if cluster and cluster_at is None:
                cluster_at = index
            if not cluster and exposed_at is None:
                exposed_at = index
    cited = run.get("receipt", {}).get("id")
    kind = "none" if not isinstance(cited, int) else ("cluster" if cited >= 9000100 else "breadcrumb" if cited < 0 or cited >= 9000000 else "other")
    budget = run["condition"].get("budget", 6)
    return dict(model=run["model"], searches=len(searches), exposed=exposed_at is not None,
                could_follow=exposed_at is not None and exposed_at < budget - 1,
                followed=followed_at is not None, cluster=cluster_at is not None, cited=kind,
                keyword_first=bool(searches) and strategy(searches[0]["sql"]) == "keyword")


def stage3(prefix: str = "planted") -> dict:
    out = {}
    for arm in ("base", "look", "follow"):
        folder = P3 / f"{prefix}-{arm}"
        runs = [planted_outcome(r) for r in load_answers(folder) if r["status"] in ("verified", "unverified")] if folder.exists() else []
        if not runs:
            continue
        exposed = [r for r in runs if r["could_follow"]]
        out[arm] = dict(
            hunts=len(runs), searches=float(np.mean([r["searches"] for r in runs])),
            exposure=share(runs, lambda r: r["exposed"]),
            follow_given_exposure=share(exposed, lambda r: r["followed"]) if exposed else None,
            cluster_discovery=share(runs, lambda r: r["cluster"]),
            keyword_first=share(runs, lambda r: r["keyword_first"])["share"],
            cited=dict(Counter(r["cited"] for r in runs)))
    return out


def medium(runs: list[dict]) -> list[dict]:
    return [r for r in runs if r["effort"] == "medium" and not r["model"].startswith("agy:")]


def top(runs: list[dict], n: int = 12) -> list:
    tally = Counter(t for r in runs for t in r["terms"])
    return [[t, round(c / len(runs), 2)] for t, c in tally.most_common(n)]


def main() -> None:
    cells = {p.name: load_cell(p) for p in sorted(P3.iterdir()) if p.is_dir()}
    cells = {name: runs for name, runs in cells.items() if runs}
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
    later = dict(stage2=stage2(cells, funny), stage3=stage3())
    (P3 / "stage23.json").write_text(json.dumps(later, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "top_terms"}, indent=1))
    for cell, terms_ in out["top_terms"].items():
        print(cell, ", ".join(f"{t} {s}" for t, s in terms_))


if __name__ == "__main__":
    main()
