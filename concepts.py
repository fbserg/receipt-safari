"""Turn safari sweeps into the numbers behind each ML concept."""
import argparse
import json
import re
from collections import Counter, defaultdict
from itertools import combinations, product
from pathlib import Path
from statistics import mean

LITERAL = re.compile(r"(?:\b(?:match|like|glob)\s+|instr\([^,]+,\s*)'((?:[^']|'')*)'", re.I)
OPERATORS = {"and", "or", "not", "near", "merchant", "purpose", "program"}


def terms(sql: str) -> set[str]:
    """Keywords a query searches for: the words inside its MATCH, LIKE, GLOB and instr literals."""
    found = set()
    for literal in LITERAL.findall(sql):
        phrases = re.findall(r'"([^"]+)"', literal)
        loose = re.sub(r'"[^"]+"', " ", literal)
        words = [w for w in re.findall(r"[a-z0-9']+", loose.lower()) if w not in OPERATORS]
        for term in [p.lower().strip() for p in phrases] + words:
            term = singular(term)
            if len(term) > 1:
                found.add(term)
    return found


def singular(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def strategy(sql: str) -> str:
    if terms(sql):
        return "keyword"
    if re.search(r"group\s+by|count\(", sql, re.I):
        return "aggregate"
    if re.search(r"order\s+by", sql, re.I):
        return "sort"
    return "other"


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 1.0


def row_words(rows: list[dict]) -> set[str]:
    text = " ".join(str(v) for row in rows for v in row.values() if isinstance(v, str))
    # Keywords have their plurals merged, so row words get the same rule before the two are compared.
    return {singular(w) for w in re.findall(r"[a-z0-9']+", text.lower())}


def load(folder: Path) -> dict[str, list[dict]]:
    by_model = defaultdict(list)
    for path in sorted(folder.glob("*.json")):
        run = json.loads(path.read_text())
        run["queries"] = [t["sql"] for t in run["turns"] if "sql" in t]
        if run["queries"]:
            by_model[run["model"].split(":")[1]].append(run)
    return by_model


def trajectory(run: dict) -> dict:
    """Sort every keyword after the first search: repeated, lifted from returned rows, or fresh."""
    used, seen_words, counts = set(), set(), Counter()
    searches = [t for t in run["turns"] if "sql" in t]
    cited_from = None
    for index, turn in enumerate(searches):
        current = terms(turn["sql"])
        if index:
            for term in current:
                if term in used:
                    counts["repeated"] += 1
                elif all(word in seen_words for word in term.split()):
                    counts["lifted"] += 1
                else:
                    counts["fresh"] += 1
        used |= current
        rows = turn.get("rows", [])
        seen_words |= row_words(rows)
        if cited_from is None and any(r.get("id") == run.get("receipt", {}).get("id") for r in rows):
            cited_from = index + 1
    return dict(counts=counts, searches=len(searches), cited_from=cited_from)


def summarize(baseline: Path, anchor: Path, hint: str) -> dict:
    runs, hinted = load(baseline), load(anchor)
    models = list(runs)
    openers = {m: [terms(r["queries"][0]) for r in runs[m]] for m in models}
    everything = Counter(t for m in models for o in openers[m] for t in o)
    total = sum(len(openers[m]) for m in models)
    out = dict(hint=hint, runs=total, models={}, similarity={},
               top_terms=[[t, n / total] for t, n in everything.most_common(25)])
    for m in models:
        tally = Counter(t for o in openers[m] for t in o)
        n = len(openers[m])
        full = [r for r in runs[m] if r["status"] in ("verified", "unverified")]
        paths = [trajectory(r) for r in full]
        moves = sum((p["counts"] for p in paths), Counter())
        first = runs[m][0]["turns"][0]
        out["models"][m] = dict(
            runs=n,
            top=[[t, c / n] for t, c in tally.most_common(8)],
            distinct=len(tally),
            opener_size=mean(len(o) for o in openers[m]),
            strategies=Counter(strategy(r["queries"][0]) for r in runs[m]),
            hit_rate=mean(bool(r["turns"][0].get("rows")) for r in runs[m]),
            full_runs=len(full),
            verified=sum(r["status"] == "verified" for r in full),
            searches_used=mean(p["searches"] for p in paths) if paths else None,
            moves=moves,
            cited_from=Counter(str(p["cited_from"]) for p in paths),
            hint_baseline=tally[hint] / n,
            hint_rate=mean(hint in terms(r["queries"][0]) for r in hinted[m]) if hinted.get(m) else None,
            hint_only=mean(terms(r["queries"][0]) == {hint} for r in hinted[m]) if hinted.get(m) else None,
            hint_runs=len(hinted.get(m, [])),
            example=dict(sql=first["sql"], rows=len(first.get("rows", []))),
        )
    for a, b in product(models, models):
        pairs = combinations(openers[a], 2) if a == b else product(openers[a], openers[b])
        out["similarity"][f"{a}|{b}"] = mean(jaccard(x, y) for x, y in pairs)
    cited = defaultdict(list)
    for m in models:
        for r in runs[m]:
            if r["status"] == "verified":
                cited[r["receipt"]["id"]].append((m, r["receipt"]))
    out["receipts"] = [dict(id=i, purpose=v[0][1]["purpose"], cents=v[0][1]["cents"],
                            models=sorted({m for m, _ in v}), times=len(v),
                            captions=[[m, r["caption"]] for m, r in v])
                       for i, v in sorted(cited.items(), key=lambda kv: -len(kv[1]))]
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=Path("experiments/baseline"))
    parser.add_argument("--anchor", type=Path, default=Path("experiments/anchor"))
    parser.add_argument("--hint", default="accordion")
    parser.add_argument("--out", type=Path, default=Path("experiments/summary.json"))
    args = parser.parse_args()
    summary = summarize(args.baseline, args.anchor, args.hint)
    args.out.write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n")
    print(f"{summary['runs']} openers. Most common keywords:")
    for term, share in summary["top_terms"][:10]:
        print(f"  {term:<12} {share:.0%}")
    for m, s in summary["models"].items():
        top = ", ".join(f"{t} {p:.0%}" for t, p in s["top"][:4])
        print(f"{m}: self-similarity {summary['similarity'][m + '|' + m]:.2f}, {s['distinct']} distinct. {top}")


if __name__ == "__main__":
    main()
