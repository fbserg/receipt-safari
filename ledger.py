"""Build and query Toronto's PCard ledger with Python's standard library."""
import csv
import html
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime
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


def publish(rows, target: Path) -> None:
    """Write rows in COLUMNS order to a new snapshot and index merchant, purpose and program."""
    # Publish only completed imports; existing readers keep their original snapshot.
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        staging = Path(temp) / "snapshot.sqlite"
        with closing(sqlite3.connect(staging)) as db:
            fields = ["id INTEGER PRIMARY KEY"] + [
                f"{name} {'INTEGER' if name == 'cents' else 'TEXT'}"
                for name in list(COLUMNS.values())[1:]
            ]
            db.execute(f"CREATE TABLE expenses ({', '.join(fields)})")
            placeholders = ", ".join("?" for _ in COLUMNS)
            db.executemany(f"INSERT INTO expenses VALUES ({placeholders})", rows)
            db.execute("CREATE INDEX by_date ON expenses(transaction_date)")
            db.execute("CREATE INDEX by_amount ON expenses(cents)")
            db.execute("""CREATE VIRTUAL TABLE words USING fts5(
                merchant, purpose, program, content='expenses', content_rowid='id')""")
            db.execute("INSERT INTO words(words) VALUES ('rebuild')")
            db.commit()
            count, = db.execute("SELECT count(*) FROM expenses").fetchone()
        staging.replace(target)
    print(f"{count:,} records in {target}")


def build(source: Path, target: Path) -> None:
    with source.open(encoding="utf-8-sig", newline="") as data:
        publish(records(csv.DictReader(data)), target)


def cents(amount: str) -> int:
    return int((Decimal(re.sub(r"[^0-9.-]", "", amount)) * 100).quantize(Decimal(1)))


def row(index: int, **known) -> tuple:
    """A row in COLUMNS order from the fields a foreign ledger has. The rest stay empty."""
    clean = {k: (html.unescape(v).strip() or None) if isinstance(v, str) else v for k, v in known.items()}
    return (index,) + tuple(clean.get(name) for name in list(COLUMNS.values())[1:])


def oklahoma(folder: Path):
    """State of Oklahoma purchase card files, FY2020 to FY2024. Cardholder names are dropped."""
    index = 0
    for path in sorted(folder.glob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as data:
            for r in csv.DictReader(data):
                index += 1
                when = datetime.strptime(r["TRANSACTION_DATE"].strip(), "%d-%b-%y")
                yield row(index, division=r["AGENCYNAME"], merchant=r["MERCHANT"], purpose=r["ITEM_DESCR"],
                          merchant_category=r.get("MCC_DESCRIPTION") or r["MCC_DESCR"], transaction_date=when.strftime("%Y-%m-%d 00:00:00"),
                          currency="USD", cents=cents(r["AMOUNT"]))


def surrey(folder: Path):
    """Surrey County Council purchase card files, 2015 to 2026. Headers change by quarter."""
    index = 0
    for path in sorted(folder.glob("*.csv")):
        # Two recent quarters are UTF-8 with a byte-order mark. The rest are Windows-1252.
        encoding = "utf-8-sig" if path.read_bytes().startswith(b"\xef\xbb\xbf") else "cp1252"
        with path.open(encoding=encoding, newline="") as data:
            reader = csv.reader(data)
            header = [re.sub(r"[^A-Z.]", "", h.upper()) for h in next(reader)]
            at = {name: header.index(key) for name, keys in SURREY_HEADERS.items() for key in keys if key in header}
            if "MCH.MCCDESCRIPTION" in header:
                at.update(purpose=header.index("MERCHANTCATEGORY"), merchant_category=header.index("MCH.MCCDESCRIPTION"))
            elif "purpose" not in at:
                at["purpose"] = at.pop("merchant_category")
            for r in reader:
                if len(r) <= at["cents"] or not r[at["cents"]].strip():
                    continue
                index += 1
                day = r[at["transaction_date"]].strip()
                year = "%Y" if re.search(r"\d{4}$", day) else "%y"
                when = datetime.strptime(day, f"%d/%m/{year}" if "/" in day else f"%d-%b-{year}")
                text = {name: r[i] for name, i in at.items() if name not in ("cents", "transaction_date") and i < len(r)}
                yield row(index, transaction_date=when.strftime("%Y-%m-%d 00:00:00"), currency="GBP",
                          cents=cents(r[at["cents"]]), **text)


SURREY_HEADERS = {
    "transaction_date": ["DATEOFTRANSACTION", "DATEOFTRANS"],
    "division": ["LADEPARTMENTINCURRINGSPEND", "DEPARTMENTINCURRINGSPEND"],
    "merchant": ["BENEFICIARY", "BENEFICARY"], "cents": ["GROSSAMOUNT", "AMOUNT"],
    "purpose": ["SUMMARYOFPURPOSEOFSPEND", "EXPENSEDESCRIPTION"], "merchant_category": ["MERCHANTCATEGORY"],
}
FOREIGN = {"oklahoma": (oklahoma, "ok_pcard"), "surrey": (surrey, "surrey_pcard")}


if __name__ == "__main__":
    # python3 ledger.py oklahoma  builds data/oklahoma.sqlite from data/ext/ok_pcard
    import sys
    reader, folder = FOREIGN[sys.argv[1]]
    publish(reader(Path("data/ext") / folder), Path("data") / f"{sys.argv[1]}.sqlite")
