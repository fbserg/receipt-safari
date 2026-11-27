"""Build and query Toronto's PCard ledger with Python's standard library."""
import csv
import sqlite3
import tempfile
from contextlib import closing
from decimal import Decimal
from pathlib import Path

COLUMNS = {
    "_id": "id", "Division": "division", "Batch-Transaction ID": "batch_id",
    "Transaction Date": "transaction_date", "Card Posting Dt": "posted",
    "Merchant Name": "merchant", "Transaction Amt.": "cents",
    "Transaction Currency": "currency", "Original Amount": "original_amount",
    "Original Currency": "original_currency", "G/L Account": "account",
    "G/L Account Description": "account_description",
    "Cost Centre / WBS Element / Order Number": "cost_centre",
    "Cost Centre / WBS Element / Order Number Description": "program",
    "Merchant Type": "merchant_type", "Merchant Type Description": "merchant_category",
    "Purpose": "purpose",
}


def records(reader: csv.DictReader):
    if set(reader.fieldnames or []) != COLUMNS.keys():
        raise ValueError("Source headers differ from the Toronto PCard schema")
    for row in reader:
        amount = row["Transaction Amt."]
        if amount not in ("", "None"):
            cents = Decimal(amount) * 100
            if cents != cents.to_integral_value():
                raise ValueError(f"Fractional cent in record {row['_id']}")
            row["Transaction Amt."] = str(int(cents))
        yield tuple(None if row[k] in ("", "None") else row[k] for k in COLUMNS)


def build(source: Path, target: Path) -> None:
    # Publish only completed imports; existing readers keep their original snapshot.
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        staging = Path(temp) / "snapshot.sqlite"
        with closing(sqlite3.connect(staging)) as db, source.open(encoding="utf-8-sig", newline="") as data:
            fields = ["id INTEGER PRIMARY KEY"] + [
                f"{name} {'INTEGER' if name == 'cents' else 'TEXT'}"
                for name in list(COLUMNS.values())[1:]
            ]
            db.execute(f"CREATE TABLE expenses ({', '.join(fields)})")
            placeholders = ", ".join("?" for _ in COLUMNS)
            db.executemany(f"INSERT INTO expenses VALUES ({placeholders})", records(csv.DictReader(data)))
            db.execute("CREATE INDEX by_date ON expenses(transaction_date)")
            db.execute("CREATE INDEX by_amount ON expenses(cents)")
            db.execute("""CREATE VIRTUAL TABLE words USING fts5(
                merchant, purpose, program, content='expenses', content_rowid='id')""")
            db.execute("INSERT INTO words(words) VALUES ('rebuild')")
            db.commit()
            count, = db.execute("SELECT count(*) FROM expenses").fetchone()
        staging.replace(target)
    print(f"{count:,} records in {target}")
