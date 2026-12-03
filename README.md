# 🧾 Receipt Safari

Give a model Toronto’s purchasing-card ledger and ask it to find something funny. What does it search for before it knows what’s in there?

Eight models ran the safari 20 times each. **81% of 158 opening searches included “costume” and 73% included “clown”.** No keyword appears in the prompt.

The runs double as a small lab for ML concepts: priors, mode collapse, homogenization, explore or exploit, in-context learning, anchoring and grounding. [Read the illustrated version](https://etc.serg.lol/ml-clowns).

| Model | Keywords in at least 18 of 20 opening searches | Overlap between its own runs | Searches used of 6 | Searched “accordion” after a one-word hint |
|---|---|---|---|---|
| Haiku 5.5 | none | 0.20 | 2.5 | 9 of 10 |
| Sonnet 5.5 | costume, pizza | 0.41 | 1.0 | 7 of 10 |
| Opus 5.5 | clown, costume, inflatable | 0.50 | 1.0 | 10 of 10 |
| Fable 5.2 | clown, raccoon, mascot, costume, magician, goat | 0.65 | 1.4 | 2 of 10 |
| Luna 6 | none | 0.16 | 2.9 | 10 of 10 |
| Terra 6.1 | clown | 0.46 | 1.6 | 8 of 10 |
| Sol 6.2 | clown | 0.27 | 1.1 | 9 of 9 |
| Astra 6.2 | inflatable, mascot, costume, rubber | 0.51 | 1.0 | 10 of 10 |

All 64 full hunts cited a receipt that matches the ledger. In 46 of them the receipt came from the first search. Of 223 keywords in later searches, 14 came from rows the model had read.

## Take a new model on safari

You need Python 3.11+ with SQLite FTS5 and a signed-in Claude Code or Codex CLI. There are no Python packages to install.

```sh
python3 safari.py prepare
python3 safari.py run claude:claude-haiku-5-5
python3 safari.py run codex:gpt-6.1-terra
python3 safari.py compare runs/*.json
```

Prepare downloads Toronto’s CSV and builds a local index once. Substitute any model ID your CLI accepts after the colon. Prefer a full model ID for published runs because aliases can change. To reuse a database, pass `--db /path/to/expenses.sqlite` to `run`. To index a saved CSV, use `prepare --csv /path/to/file.csv`.

Each run gives the model six SQL attempts, up to 25 rows per attempt, and one final receipt to cite. The runner executes the SQL against read-only data and returns the rows to the model. It saves the prompt, SQL in order, rows, errors, answer and database fingerprint in a new JSON file under `runs/`. Runs use your CLI account and may incur usage charges.

The runner keeps your personal setup away from the model. Claude Code starts in safe mode with a one-line system prompt and no tools. Codex starts with a private home directory that holds only your sign-in. Both run at medium reasoning effort. Protocol 1 runs lacked this isolation, so compare protocol 2 runs only with each other.

## Repeat the experiments

```sh
python3 safari.py sweep claude:claude-haiku-5-5 codex:gpt-6-luna --out experiments/baseline
python3 safari.py sweep claude:claude-haiku-5-5 codex:gpt-6-luna --n 10 --full 0 --hint accordion --out experiments/anchor
python3 concepts.py
```

`sweep` runs each model 20 times, 8 at a time. The first 8 runs of a model use all six searches and the other 12 stop after the first search. `--hint WORD` adds “For example, you could search for WORD.” to the prompt. `concepts.py` reads both folders and writes `experiments/summary.json` with the numbers behind every chart.

`experiments/` holds the 240 runs behind the table above. A keyword is a word inside a query’s MATCH or LIKE text, with plurals merged. Overlap is the shared keywords of two searches divided by all their keywords, averaged over every pair. A later keyword counts as lifted when the model had not searched for it and every word of it appeared in rows returned earlier. A common word can match by chance, so that count is a ceiling. The full hunts are 8 per model, which is a small sample. Temperature is untested because neither CLI exposes it.

## The preregistered study

`PREREG.md` fixes the claim, the hypotheses and their kill conditions, and records seven dated amendments. A December supplement compares the same two Claude model IDs across Claude Code and Antigravity. Protocol 3 adds conditions to the same prompt: the goal word (funny, unusual, suspicious), the schema sentence, five instruction arms, the search budget, reasoning effort, two further ledgers and a ledger with planted rows. Gemini models run through the Antigravity CLI with a private home directory.

```sh
just ledgers        # Toronto download, Oklahoma and Surrey builds, planted copies
./stages.sh 1       # stages 1 to 4, each tops up to its target
python3 resume_planted.py neon carbon hydrogen   # resume planted hunts for available Gemini IDs
python3 cli_control.py collect   # ten shuffled blocks for the matched CLI supplement
just paper          # statistics, tables, figures and paper/main.pdf
just verify         # second implementation of the main measures, standard library only
```

`experiments/cli-control/` holds the supplemental attempts by block and goal. Claude Code 2.1.334 and Antigravity 1.5.22 ran the supplement. Its runs are excluded from the original analyses.

`experiments/p3/` holds every protocol 3 run, failed ones included. `analysis.py` and `corpus.py` write `results.json`, `norms.json` and `reach.json` there, and `paper/build.py` turns those into every number, table and figure in `paper/main.tex`. `just paper` needs `uv`, `tectonic` and the files below.

`data/` is not in the repository. `just ledgers` expects these under `data/ext/`:

| Folder | Source | Licence |
|---|---|---|
| `ok_pcard/` | Oklahoma purchase card transactions, yearly CSVs from data.ok.gov | CC BY |
| `surrey_pcard/` | Surrey County Council procurement card spend, monthly CSVs | Open Government Licence v3 |
| `humornorms/humor_dataset.csv` | Engelthaler and Hills (2018) humour norms for 4,997 words | research use, see the authors' repository |

`ledger.py` drops cardholder names from the Oklahoma file.

## Read a single run

`compare` prints a Markdown table of each model’s first SQL search, follow-ups and receipt check. A verified receipt means a returned row included the cited ID and the ledger agrees with the submitted amount and purpose. The caption and its interpretation are up to the reader.

Want to add a model? Open an issue with its full model ID, snapshot fingerprint, first query, follow-ups and receipt ID. Include a caption if the receipt deserves one. The city updates the ledger, so keep the snapshot for exact comparisons.

Contains information licensed under the [Open Government Licence – Toronto](https://open.toronto.ca/open-data-license/). [Get the original PCard Expenditures dataset](https://open.toronto.ca/dataset/pcard-expenditures/).
