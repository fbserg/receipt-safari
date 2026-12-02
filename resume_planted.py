"""Resume registered Gemini planted hunts in rounds across the available cells."""
import argparse
import json
import random
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from itertools import zip_longest
from pathlib import Path

from safari import fingerprint, hunt

MODELS = ("neon", "carbon", "hydrogen", "argon", "flash")


def missing(models):
    groups = []
    for ledger, prefix, target in (("toronto", "", 20), ("oklahoma", "oklahoma-", 10)):
        db = Path("data") / (prefix + "planted.sqlite")
        digest = fingerprint(db)
        for arm in ("base", "look", "follow"):
            folder = Path("experiments/p3") / (prefix + "planted-" + arm)
            condition = {}
            if ledger != "toronto":
                condition["ledger"] = ledger
            if arm != "base":
                condition["arm"] = arm
            for name in models:
                model = "agy:gemini-3.8-flash" if name == "flash" else f"agy:gemini-4-{name}"
                done = 0
                for path in folder.glob(model.replace(":", "-") + "-*.json"):
                    run = json.loads(path.read_text())
                    if (run["snapshot_sha256"], run["model"], run["effort"], run["condition"]) != (digest, model, "medium", condition):
                        raise ValueError(f"Run configuration changed at {path}")
                    done += run["status"] in ("verified", "unverified")
                if done < target:
                    groups.append([(model, db, folder, digest, condition)] * (target - done))
    random.Random(20261202).shuffle(groups)
    return (job for round_ in zip_longest(*groups) for job in round_ if job)


def collect(models):
    jobs = missing(models)
    with ThreadPoolExecutor(6) as pool:
        active = set()
        while True:
            while len(active) < 6:
                job = next(jobs, None)
                if job is None:
                    break
                model, db, folder, digest, condition = job
                active.add(pool.submit(hunt, model, db, folder, digest, **condition))
            if not active:
                return
            done, active = wait(active, return_when=FIRST_COMPLETED)
            for attempt in done:
                try:
                    attempt.result()
                except (json.JSONDecodeError, KeyError):
                    pass  # The harness has recorded the failed response. Finish the other cells.
                # Provider failures stop dispatch. The pool drains attempts already in flight.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", choices=MODELS, nargs="+", help="original model IDs available in Antigravity")
    args = parser.parse_args()
    collect(list(dict.fromkeys(args.models)))
