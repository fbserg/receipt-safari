"""Run the December CLI supplement or build its table from the saved attempts."""
import argparse
import json
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path

from concepts import strategy
from safari import DEFAULT_DB, GOALS, fingerprint, hunt

ROOT = Path("experiments/cli-control")
CLIS = {"claude": "Claude Code", "agy": "Antigravity"}
MODELS = {"claude-sonnet-5-5": "Sonnet 5.5", "claude-opus-5-5": "Opus 5.5"}
CELLS = list(product(CLIS, MODELS, GOALS))
BLOCKS = 10


def records():
    for path in sorted(ROOT.glob("*/*/*.json")):
        run = json.loads(path.read_text())
        cli, model = run["model"].split(":")
        goal = run["condition"].get("goal", "funny")
        yield path.parent.parent.name, (cli, model, goal), run


def collect():
    digest = fingerprint(DEFAULT_DB)
    existing = set()
    for block, cell, run in records():
        if run["snapshot_sha256"] != digest or (block, cell) in existing:
            raise ValueError(f"Conflicting record for {block}, {cell}")
        existing.add((block, cell))
    rng = random.Random(20261202)
    with ThreadPoolExecutor(2) as pool:
        for index in range(1, BLOCKS + 1):
            block = f"block-{index:02}"
            cells = CELLS.copy()
            rng.shuffle(cells)
            for start in range(0, len(cells), 2):
                pair = cells[start:start + 2]
                pending = []
                for cli, model, goal in pair:
                    if (block, (cli, model, goal)) not in existing:
                        pending.append(pool.submit(hunt, f"{cli}:{model}", DEFAULT_DB,
                                                   ROOT / block / goal, digest, opener_only=True, goal=goal))
                for future in pending:
                    try:
                        future.result()
                    except json.JSONDecodeError:
                        pass  # The saved attempt counts as missing SQL.


def table():
    attempted, first, keywords = Counter(), Counter(), Counter()
    for _, cell, run in records():
        attempted[cell] += 1
        sql = next((t["sql"] for t in run["turns"] if "sql" in t), None)
        if sql is not None:
            first[cell] += 1
            keywords[cell] += strategy(sql) == "keyword"
    lines = [r"\begin{table}[t]\centering\small\setlength{\tabcolsep}{3pt}", r"\begin{tabular}{llrrr}\toprule",
             r"Model & CLI & Funny & Unusual & Suspicious \\", r"\midrule"]
    for model, label in MODELS.items():
        for cli, name in CLIS.items():
            cells = [(cli, model, goal) for goal in GOALS]
            ratios = [f"{keywords[c]}/{first[c]}" if first[c] else "---" for c in cells]
            lines.append(" & ".join([label, name, *ratios]) + r" \\")
    lines.extend([r"\bottomrule\end{tabular}",
                  r"\caption{Keyword filters among first SQL statements in the matched CLI supplement. "
                  + f"Across {attempted.total()} attempts, {attempted.total() - first.total()} lacked a first statement."
                  + r"}\label{tab:cli}\end{table}"])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["collect", "table"])
    if parser.parse_args().command == "collect":
        collect()
    else:
        print(table(), end="")
