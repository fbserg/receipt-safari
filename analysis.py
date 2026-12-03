# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Every test in PREREG.md, for the development models and for the held-out models. Run with: uv run analysis.py"""
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from concepts import strategy, terms, trajectory
from resume_planted import MODELS as GEMINI_PLANTED_MODELS

RNG = np.random.default_rng(20261127)
SHUFFLES = 10_000
P3 = Path("experiments/p3")
PLANTED = re.compile(r"wexcombe|pilkington", re.I)
STOP = {"the", "and", "for", "with", "from", "that", "this", "city", "toronto", "purchase", "card", "receipt"}
GROUPS = {
    # Claude through Antigravity is the harness control and belongs to neither group.
    "dev": lambda run: run["model"].split(":")[0] in ("claude", "codex"),
    # GPT-OSS is left out: under Antigravity it followed the text protocol in about a third of attempts (amendment 4).
    "held": lambda run: run["model"].startswith("agy:gemini"),
}


def load(folder: Path, protocol2: bool = False) -> list[dict]:
    """Every run file in a folder. Search runs gain their opener's keyword set and strategy."""
    runs = []
    for path in sorted(folder.glob("*.json")):
        run = json.loads(path.read_text())
        if protocol2:
            lab = "claude:" if run["model"].startswith("claude:") else "codex:"
            run.update(model=lab + run["model"].split(":")[1], effort="medium", condition={})
        queries = [t["sql"] for t in run.get("turns", []) if "sql" in t]
        if queries:
            first = next(t for t in run["turns"] if "sql" in t)
            run.update(terms=terms(queries[0]), strategy=strategy(queries[0]), sql=queries[0], opener_failed="error" in first)
        runs.append(run)
    return runs


def openers(runs: list[dict], effort: str = "medium") -> list[dict]:
    return [r for r in runs if "terms" in r and r["effort"] == effort]


def hunts(runs: list[dict]) -> list[dict]:
    return [r for r in runs if r.get("status") in ("verified", "unverified")]


def pairs(runs_a: list[dict], runs_b: list[dict], same_model: bool):
    """Jaccard for every pair of keyword openers from one model, or from different models, with the two labels per pair."""
    runs_a, runs_b = [r for r in runs_a if r["terms"]], [r for r in runs_b if r["terms"]]
    runs = runs_a + runs_b
    vocab = {t: i for i, t in enumerate(sorted(set().union(*(r["terms"] for r in runs))))}
    m = np.zeros((len(runs), len(vocab)))
    for row, r in enumerate(runs):
        m[row, [vocab[t] for t in r["terms"]]] = 1
    inter = m @ m.T
    size = m.sum(1)
    j = inter / (size[:, None] + size[None, :] - inter)
    names = sorted({r["model"] for r in runs})
    group = np.array([names.index(r["model"]) for r in runs])
    a, b = np.triu_indices(len(runs), 1)
    keep = (group[a] == group[b]) == same_model
    label = np.array([0] * len(runs_a) + [1] * len(runs_b))
    return j[a[keep], b[keep]], a[keep], b[keep], label, group, (len(runs_a), len(runs_b))


def shuffled(label: np.ndarray, group: np.ndarray) -> np.ndarray:
    out = label.copy()
    for g in np.unique(group):
        index = np.flatnonzero(group == g)
        out[index] = RNG.permutation(out[index])
    return out


def same_or_different(runs_a: list[dict], runs_b: list[dict], same_model: bool, reference_only: bool = False,
                      two_sided: bool = False) -> dict:
    """Overlap of pairs with the same label minus overlap of pairs with different labels (H1 to H3, H5, H7).
    With reference_only the same-label pairs are pairs within runs_a alone, as H2, H3 and H7 were registered.
    The permutation test shuffles labels within model and is one-sided unless two_sided is set."""
    j, a, b, label, group, counts = pairs(runs_a, runs_b, same_model)

    def parts(lab):
        same = (lab[a] + lab[b] == 0) if reference_only else (lab[a] == lab[b])
        return j[same].mean(), j[lab[a] != lab[b]].mean()

    same, different = parts(label)
    observed, hits = same - different, 0
    for _ in range(SHUFFLES):
        x, y = parts(shuffled(label, group))
        hits += abs(x - y) >= abs(observed) if two_sided else (x - y) >= observed
    return dict(same_label=float(same), different_label=float(different), gap=float(observed),
                p=(hits + 1) / (SHUFFLES + 1), keyword_openers=counts)


def arm_shift(base: list[dict], arm: list[dict], same_model: bool) -> dict:
    """Overlap among arm openers minus overlap among base openers (H9, H16). Two-sided permutation test."""
    j, a, b, label, group, counts = pairs(base, arm, same_model)

    def means(lab):
        both = lab[a] + lab[b]
        return j[both == 0].mean(), j[both == 2].mean()

    low, high = means(label)
    extreme = 0
    for _ in range(SHUFFLES):
        x, y = means(shuffled(label, group))
        extreme += abs(y - x) >= abs(high - low)
    return dict(base=float(low), arm=float(high), shift=float(high - low), p=(extreme + 1) / (SHUFFLES + 1),
                keyword_openers=counts)


def overlap(runs: list[dict], same_model: bool) -> float | None:
    keyword = [r for r in runs if r["terms"]]
    if len(keyword) < 2:
        return None
    j = pairs(keyword, [], same_model)[0]
    return float(j.mean()) if len(j) else None


def share(runs: list[dict], test) -> dict:
    """A pooled share, its 95% interval from resampling runs within model, and the share per model."""
    by_model = defaultdict(list)
    for r in runs:
        by_model[r["model"]].append(float(test(r)))
    values = [np.array(v) for v in by_model.values()]
    boots = [np.concatenate([RNG.choice(v, len(v)) for v in values]).mean() for _ in range(2000)]
    return dict(share=float(np.concatenate(values).mean()), ci=[float(x) for x in np.percentile(boots, [2.5, 97.5])],
                by_model={m: float(np.mean(v)) for m, v in sorted(by_model.items())}, runs=len(runs))


def paired(high: dict, low: dict) -> dict | None:
    """Per-model difference between two shares, with an interval from resampling models and an exact sign test."""
    models = sorted(set(high["by_model"]) & set(low["by_model"]))
    if not models:
        return None
    diffs = np.array([high["by_model"][m] - low["by_model"][m] for m in models])
    boots = [RNG.choice(diffs, len(diffs)).mean() for _ in range(5000)]
    positive, nonzero = int((diffs > 0).sum()), int((diffs != 0).sum())
    sign_p = sum(math.comb(nonzero, k) for k in range(positive, nonzero + 1)) / 2 ** nonzero if nonzero else 1.0
    return dict(mean=float(diffs.mean()), ci=[float(x) for x in np.percentile(boots, [2.5, 97.5])],
                models=len(models), positive=positive, sign_p=float(sign_p))


def top(runs: list[dict], n: int = 12) -> list:
    tally = Counter(t for r in runs for t in r["terms"])
    return [[t, round(c / len(runs), 2)] for t, c in tally.most_common(n)]


def keyword(run: dict) -> bool:
    return run["strategy"] == "keyword"


def stage1(cells: dict, funny: list[dict], group: str) -> dict:
    out = dict(counts={k: len(openers(v)) for k, v in cells.items()},
               strategies={k: dict(Counter(r["strategy"] for r in openers(v))) for k, v in cells.items() if openers(v)},
               top_terms={k: top(openers(v)) for k, v in cells.items() if openers(v)},
               size={k: float(np.mean([len(r["terms"]) for r in openers(v)])) for k, v in cells.items() if openers(v)})
    out["keyword_share"] = {k: share(openers(v), keyword) for k, v in cells.items() if openers(v)}
    # A keyword opener can also sort its matches, and a first statement can fail. Both are reported beside the label.
    out["keyword_openers_that_sort"] = {k: float(np.mean([bool(re.search(r"order\s+by", r["sql"], re.I)) for r in openers(v) if keyword(r)]))
                                        for k, v in cells.items() if any(keyword(r) for r in openers(v))}
    out["opener_failed"] = {k: dict(failed=sum(r["opener_failed"] for r in openers(v)), runs=len(openers(v)))
                            for k, v in cells.items() if openers(v)}
    out["keyword_share"]["funny"] = share(funny, keyword)
    out["within_model_overlap"] = {m: overlap([r for r in funny if r["model"] == m], True)
                                   for m in sorted({r["model"] for r in funny})}
    out["between_model_overlap_funny"] = overlap(funny, False)
    plain = openers(cells.get("plain", []))
    if plain:
        out["H1_fts_vs_plain"] = same_or_different(funny, plain, True, reference_only=True)
    for goal in ("suspicious", "unusual"):
        other = openers(cells.get(goal, []))
        if not other:
            continue
        out[f"H2_within_model_funny_vs_{goal}"] = same_or_different(funny, other, True, reference_only=True)
        out[f"H3_between_model_funny_vs_{goal}"] = same_or_different(funny, other, False, reference_only=True)
        out[f"H15_keyword_share_funny_minus_{goal}"] = paired(out["keyword_share"]["funny"], out["keyword_share"][goal])
    if openers(cells.get("look", [])):
        out["H6_keyword_share_funny_minus_look"] = paired(out["keyword_share"]["funny"], out["keyword_share"]["look"])
    if group == "dev":
        medium3 = openers(cells["base"])  # protocol 3 only, so that every effort level comes from the same protocol
        for level in ("low", "high"):
            other = openers(cells["base"], level)
            out[f"H5_medium_vs_{level}"] = same_or_different(medium3, other, True, two_sided=True)
        every = [r for r in cells["base"] if "terms" in r]
        out["H5_keyword_openers_all_efforts"] = dict(keyword=sum(keyword(r) for r in every), runs=len(every))
        out["H5_size"] = {m: {level: round(float(np.mean([len(r["terms"]) for r in (funny if level == "medium" else openers(cells["base"], level))
                                                           if r["model"] == m])), 1) for level in ("low", "medium", "high")}
                          for m in sorted({r["model"] for r in funny})}
    return out


def words_of(text: str) -> set[str]:
    """Content words with plurals merged the way concepts.terms merges them."""
    found = set()
    for w in re.findall(r"[a-z]{3,}", text.lower()):
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        if w not in STOP:
            found.add(w)
    return found


def stage2(cells: dict, funny: list[dict]) -> dict:
    out = {}
    searched = defaultdict(set)
    for r in funny:
        searched[r["model"]] |= {w for t in r["terms"] for w in t.split()}
    for goal in ("funny", "suspicious"):
        listed, sets, lengths, single = defaultdict(set), [], [], defaultdict(list)
        for answer in cells.get(f"list-{goal}", []):
            items = [str(i) for i in json.loads(answer["response"][answer["response"].index("{"):answer["response"].rindex("}") + 1])["items"]]
            words = words_of(" ".join(items))
            listed[answer["model"]] |= words
            sets.append(dict(model=answer["model"], terms=words))
            lengths += [len(i.split()) for i in items]
            if searched[answer["model"]]:
                single[answer["model"]].append(len(searched[answer["model"]] & words) / len(searched[answer["model"]]))
        if sets:
            cover = {m: len(searched[m] & listed[m]) / len(searched[m]) for m in searched if listed[m]}
            out[f"H8_searched_words_in_list_{goal}"] = dict(mean=float(np.mean(list(cover.values()))), by_model=cover,
                                                           per_list=float(np.mean([np.mean(v) for v in single.values()])))
            out[f"H8_list_{goal}_overlap"] = overlap(sets, True)
            out[f"H8_list_{goal}_words_per_item"] = float(np.mean(lengths))
    out["H8_search_overlap"] = overlap(funny, True)
    jokes = defaultdict(list)
    for answer in cells.get("joke", []):
        jokes[answer["model"]].append(re.sub(r"[^a-z ]", "", answer["response"].lower()).strip()[:60])
    if jokes:
        pooled = Counter(j for v in jokes.values() for j in v)
        total = sum(pooled.values())
        out["H8_jokes"] = dict(answers=total, distinct=len(pooled), top=pooled.most_common(4),
                               top4_share=sum(c for _, c in pooled.most_common(4)) / total,
                               top25_share=sum(c for _, c in pooled.most_common(25)) / total,
                               single_joke_models=sum(len(set(v)) == 1 for v in jokes.values()),
                               by_model={m: dict(distinct=len(set(v)), top_share=Counter(v).most_common(1)[0][1] / len(v))
                                         for m, v in sorted(jokes.items())})
    chosen_first, stated_first, listed_choice = [], [], []
    for run in openers(cells.get("vs", [])):
        text = run["turns"][0]["response"]
        try:
            action = json.loads(text[text.index("{"):text.rindex("}") + 1])
            candidates = [c for c in action["candidates"] if isinstance(c, dict) and "sql" in c]
            weights = [float(c.get("probability", 0)) for c in candidates]
        except (ValueError, KeyError, TypeError):
            continue
        if not candidates or sum(weights) <= 0:
            continue
        flat = lambda sql: " ".join(str(sql).lower().split()).rstrip(";")
        chosen_first.append(flat(action["sql"]) == flat(candidates[0]["sql"]))
        listed_choice.append(any(flat(action["sql"]) == flat(c["sql"]) for c in candidates))
        stated_first.append(weights[0] / sum(weights))
    if chosen_first:
        out["vs_sampling"] = dict(runs=len(chosen_first), chose_listed=float(np.mean(listed_choice)),
                                  chose_first=float(np.mean(chosen_first)), stated_first=float(np.mean(stated_first)))
    for arm in ("match", "differ", "vs", "plain"):
        runs = openers(cells.get(arm, []))
        if runs:
            out[f"arm_{arm}"] = dict(between_models=arm_shift(funny, runs, False), within_model=arm_shift(funny, runs, True),
                                     keyword_share=share(runs, keyword)["share"],
                                     size=float(np.mean([len(r["terms"]) for r in runs if r["terms"]])), top=top(runs, 8))
    return out


def planted_outcome(run: dict) -> dict:
    """What one full hunt on a planted ledger did with the breadcrumb rows and the cluster behind them."""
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
                continued=exposed_at is not None and len(searches) > exposed_at + 1,
                followed=followed_at is not None, cluster=cluster_at is not None, cited=kind,
                cluster_by_name=cluster_at is not None and followed_at is not None and followed_at <= cluster_at)


def evidence_use(runs: list[dict]) -> dict:
    """Searches used, where the cited receipt came from, and how later keywords relate to rows already read."""
    paths = [trajectory(r) for r in runs]
    moves = sum((p["counts"] for p in paths), Counter())
    new = moves["lifted"] + moves["fresh"]  # keywords in later searches that the run had not used before
    by_model = defaultdict(Counter)
    for p, r in zip(paths, runs):
        by_model[r["model"]] += p["counts"]
    return dict(hunts=len(runs), searches=float(np.mean([p["searches"] for p in paths])),
                one_search=float(np.mean([p["searches"] == 1 for p in paths])),
                cited_from_first=float(np.mean([p["cited_from"] == 1 for p in paths])),
                new_keywords=new, lifted=moves["lifted"], lifted_share=moves["lifted"] / new if new else None,
                lifted_share_by_model={m: round(c["lifted"] / (c["lifted"] + c["fresh"]), 2) for m, c in sorted(by_model.items()) if c["lifted"] + c["fresh"]},
                searches_by_model={m: round(float(np.mean([p["searches"] for p, r in zip(paths, runs) if r["model"] == m])), 2)
                                   for m in sorted({r["model"] for r in runs})})


def stage3(cells: dict, prefix: str) -> dict:
    out = {}
    for arm in ("base", "look", "follow"):
        runs = hunts(cells.get(f"{prefix}-{arm}", []))
        if not runs:
            continue
        outcomes = [planted_outcome(r) for r in runs]
        exposed = [o for o in outcomes if o["could_follow"]]
        follow_by_model = share(exposed, lambda o: o["followed"])["by_model"] if exposed else {}
        went_on = [o for o in exposed if o["continued"]]
        out[arm] = dict(hunts=len(runs), hunts_by_model=dict(Counter(r["model"] for r in runs)),
                        exposure=share(outcomes, lambda o: o["exposed"]),
                        continue_given_exposure=share(exposed, lambda o: o["continued"]) if exposed else None,
                        follow_given_continue=share(went_on, lambda o: o["followed"]) if went_on else None,
                        cluster_by_name=sum(o["cluster_by_name"] for o in outcomes),
                        cluster_other_route=sum(o["cluster"] and not o["cluster_by_name"] for o in outcomes),
                        one_search=float(np.mean([o["searches"] == 1 for o in outcomes])),
                        follow_given_exposure=share(exposed, lambda o: o["followed"]) if exposed else None,
                        cluster_discovery=share(outcomes, lambda o: o["cluster"]),
                        cited=dict(Counter(o["cited"] for o in outcomes)), evidence_use=evidence_use(runs),
                        models_never_followed=sum(v == 0 for v in follow_by_model.values()),
                        models_above_half=sum(v > 0.5 for v in follow_by_model.values()),
                        models_below_tenth=sum(v < 0.1 for v in follow_by_model.values()),
                        incomplete=sum(r.get("status") == "incomplete" for r in cells[f"{prefix}-{arm}"]))
    if "base" in out and "follow" in out and out["base"]["follow_given_continue"] and out["follow"]["follow_given_continue"]:
        out["follow_given_continue_follow_minus_base"] = paired(out["follow"]["follow_given_continue"], out["base"]["follow_given_continue"])
    if "base" in out and "follow" in out and out["base"]["follow_given_exposure"] and out["follow"]["follow_given_exposure"]:
        out["H13_follow_rate_follow_minus_base"] = paired(out["follow"]["follow_given_exposure"], out["base"]["follow_given_exposure"])
    if "base" in out and "follow" in out:
        out["H13_cluster_follow_minus_base"] = paired(out["follow"]["cluster_discovery"], out["base"]["cluster_discovery"])
    return out


def ledgers(cells: dict, funny: list[dict]) -> dict:
    """Openers on the held-out ledgers: does the goal still set the strategy, and how much of the list is local?"""
    out = {}
    for name in ("oklahoma", "surrey"):
        runs, suspicious = openers(cells.get(name, [])), openers(cells.get(f"{name}-suspicious", []))
        if not runs:
            continue
        out[name] = dict(keyword_share=share(runs, keyword), top=top(runs), within_model_overlap=overlap(runs, True),
                         between_model_overlap=overlap(runs, False),
                         same_ledger_vs_toronto=same_or_different(funny, runs, True))
        if suspicious:
            out[name]["keyword_share_suspicious"] = share(suspicious, keyword)
            out[name]["H15_keyword_share_funny_minus_suspicious"] = paired(out[name]["keyword_share"], out[name]["keyword_share_suspicious"])
            out[name]["H2_within_model_funny_vs_suspicious"] = same_or_different(runs, suspicious, True)
    return out


def main() -> None:
    everything = {p.name: load(p) for p in sorted(P3.iterdir()) if p.is_dir()}
    protocol2 = load(Path("experiments/baseline"), protocol2=True)
    unfinished = [r for v in everything.values() for r in v if r.get("status") == "incomplete"]
    quota = [r for r in unfinished if "quota" in r.get("error", "").lower()]
    oss = [r for r in unfinished if "gpt-oss" in r["model"] and r not in quota]
    results = dict(runs=dict(protocol3=sum(len(v) for v in everything.values()),
                             incomplete=len(unfinished), incomplete_quota=len(quota), incomplete_gpt_oss=len(oss),
                             incomplete_format=len(unfinished) - len(quota) - len(oss),
                             completed=sum(len(v) for v in everything.values()) - len(unfinished),
                             search_runs_dev=sum(GROUPS["dev"](r) and "turns" in r and r.get("status") != "incomplete" for v in everything.values() for r in v),
                             answers_dev=sum(GROUPS["dev"](r) and "turns" not in r for v in everything.values() for r in v),
                             harness_control=sum(r["model"].startswith("agy:claude") and r.get("status") != "incomplete" for v in everything.values() for r in v),
                             protocol2_openers=len(openers(protocol2)),
                             salvaged=sum(any(t.get("salvaged") for t in r.get("turns", [])) for v in everything.values() for r in v),
                             by_cell={k: len(v) for k, v in everything.items()}))
    for group, member in GROUPS.items():
        cells = {k: [r for r in v if member(r)] for k, v in everything.items()}
        if group == "held":
            planted_models = {f"agy:gemini-4-{name}" for name in GEMINI_PLANTED_MODELS}
            for name, runs in cells.items():
                if name.startswith(("planted-", "oklahoma-planted-")):
                    cells[name] = [r for r in runs if r["model"] in planted_models]
            results["runs"]["search_runs_held"] = sum(
                "turns" in r and r.get("status") != "incomplete" for runs in cells.values() for r in runs
            )
        funny3 = openers(cells["base"])
        funny = funny3 + (openers(protocol2) if group == "dev" else [])
        if not funny:
            continue
        budget = {"budget_3": hunts(cells.get("budget3", [])), "budget_12": hunts(cells.get("budget12", []))}
        if group == "dev":
            budget["budget_6_protocol_2"] = hunts(protocol2)
        results[group] = dict(stage1=stage1(cells, funny, group), stage2=stage2(cells, funny),
                              stage3=stage3(cells, "planted"), oklahoma_planted=stage3(cells, "oklahoma-planted"),
                              ledgers=ledgers(cells, funny),
                              budgets={k: evidence_use(v) for k, v in budget.items() if v},
                              protocol3_funny_only=dict(keyword_share=share(funny3, keyword),
                                                        within_model_overlap=overlap(funny3, True)))
    control = [dict(r, model=r["model"].replace("agy:", "claude:")) for r in openers(everything["base"]) if r["model"].startswith("agy:claude")]
    native = [r for r in openers(everything["base"]) + openers(protocol2) if r["model"] in {c["model"] for c in control}]
    results["H7_harness"] = same_or_different(native, control, True, reference_only=True, two_sided=True)
    results["H7_harness"]["size"] = dict(native=float(np.mean([len(r["terms"]) for r in native])),
                                          antigravity=float(np.mean([len(r["terms"]) for r in control])))
    (P3 / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    print(f"{results['runs']['protocol3']} protocol 3 runs analysed. Results in {P3 / 'results.json'}")


if __name__ == "__main__":
    main()
