# One command rebuilds every statistic, table, figure and the PDF from the run files: just paper
default: paper

# Download Toronto's ledger and build the foreign and planted ledgers (needs data/ext, see README)
ledgers:
    python3 safari.py prepare
    python3 ledger.py oklahoma
    python3 ledger.py surrey
    python3 plant.py toronto
    python3 plant.py oklahoma

# Statistics from the run files. corpus.py needs the Toronto ledger and the word norms.
analysis:
    PYTHONHASHSEED=0 uv run -q analysis.py
    PYTHONHASHSEED=0 uv run -q corpus.py > /dev/null

# The second implementation of the main measures, standard library only
verify:
    python3 -I verify.py

paper: analysis
    python3 cli_control.py table > paper/tab_cli.tex
    uv run -q paper/build.py
    cd paper && tectonic main.tex
