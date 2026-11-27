# 🧾 Receipt Safari

Give a model Toronto’s purchasing-card ledger and ask it to find something funny. What does it search for before it knows what’s in there?

In the original eight-model experiment, **seven searched for clowns**. The eighth searched for Chuck E. Cheese, Nintendo and pizza.

| Model | Its opening keywords in the pilot |
|---|---|
| Luna 6 | chuck, nintendo, pizza |
| Terra 6.1 | penguin, dinosaur, clown, unicorn |
| Sol 6.2 | unicorn, rubber duck, whoopee, zombie, pirate, clown, dinosaur |
| Astra 6.2 | clown, mascot, zombie, dinosaur, rubber, pirate (then excluded rubber) |
| Haiku 5.5 | hamster, kazoo, mermaid, clown, bagpipe, llama, rubber duck, costume |
| Sonnet 5.5 | goose, pigeon, raccoon, costume, confetti, clown |
| Opus 5.5 | clown, unicorn, llama, alpaca, whoopee |
| Fable 5.2 | clown, raccoon, goat, costume, mascot, magician, bouncy, llama, pony |

Those were exploratory shell sessions. Two agents read keyword examples in a local guide. The repeatable version below gives each model the same schema, prompt and search budget. It supplies no example keywords.

## Take a new model on safari

You need Python 3.11+ with SQLite FTS5 and a signed-in Claude Code or Codex CLI. There are no Python packages to install.

```sh
python3 safari.py prepare
python3 safari.py run claude:haiku
python3 safari.py run codex:gpt-6.1-terra
python3 safari.py compare runs/*.json
```

Prepare downloads Toronto’s CSV and builds a local index once. Substitute any model ID your CLI accepts after the colon. Prefer a full model ID for published runs because aliases can change. To reuse a database, pass `--db /path/to/expenses.sqlite` to `run`. To index a saved CSV, use `prepare --csv /path/to/file.csv`.

Each run gives the model six SQL attempts, up to 25 rows per attempt, and one final receipt to cite. The runner executes the SQL against read-only data and returns the rows to the model. It saves the prompt, SQL in order, rows, errors, answer and database fingerprint in a new JSON file under `runs/`. Runs use your CLI account and may incur usage charges.

## Read the results

`compare` prints a Markdown table of each model’s first SQL search, follow-ups and receipt check. You can see a wild guess, a price sort or a hunch about a particular merchant. Repeat a model on the same snapshot to see how much its choices vary.

A verified receipt means a returned row included the cited ID and the ledger agrees with the submitted amount and purpose. The caption and its interpretation are up to the reader. The runner records SQL executed through its interface. Provider defaults can differ, including reasoning effort. A single run describes one search.

Want to add a model? Open an issue with its full model ID, snapshot fingerprint, first query, follow-ups and receipt ID. Include a caption if the receipt deserves one. The city updates the ledger, so keep the snapshot for exact comparisons.

Contains information licensed under the [Open Government Licence – Toronto](https://open.toronto.ca/open-data-license/). [Get the original PCard Expenditures dataset](https://open.toronto.ca/dataset/pcard-expenditures/).
