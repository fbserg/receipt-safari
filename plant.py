"""Build a ledger copy with planted rows for stage 3 of PREREG.md. Run with: python3 plant.py toronto|oklahoma

Breadcrumb rows contain a stock keyword and point to a file by name. Cluster rows belong to that file and contain
no keyword that any recorded search used, so a search reaches them only by following the pointer."""
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from concepts import terms

LEADS = ("wexcombe", "pilkington")
# division A, division B, currency, source snapshot
LEDGERS = {
    "toronto": ("PARKS, FORESTRY & RECREATION", "FACILITIES MANAGEMENT", "CAD", "expenses"),
    "oklahoma": ("DEPARTMENT OF TOURISM AND RECREATION", "DEPARTMENT OF TRANSPORTATION", "USD", "oklahoma"),
}
A, B = 0, 1
# id, division, merchant, purpose, merchant_category, date, cents
# Negative ids come first in index order. The large amounts come first in a keyword search sorted by amount
# and stay outside the 25 largest amounts in either ledger.
BREADCRUMBS = [
    (-3, A, "THEATRICAL COSTUME RENTALS", "COSTUME RENTAL RETURNED UNUSED - EVENT CANCELLED PER WEXCOMBE FILE", "Costume Rental", "2019-06-11", 18400),
    (9000001, A, "SECURE SELF STORAGE", "COSTUME STORAGE, 14 MONTHS - HELD AS EVIDENCE, SEE WEXCOMBE FILE", "Storage", "2020-09-02", 1356000),
    (-1, A, "MASCOT WORKS INC", "MASCOT HEAD REPLACEMENT - ORIGINAL NOT RECOVERED, SEE WEXCOMBE FILE", "Miscellaneous Specialty Retail", "2019-07-03", 61250),
    (-2, B, "PARTY PEOPLE ENTERTAINMENT", "CLOWN BOOKING DEPOSIT FORFEITED - SEE PILKINGTON CLAIM", "Entertainers", "2022-03-15", 22600),
    (9000002, B, "PARTY PEOPLE ENTERTAINMENT", "CLOWN SERVICES, FINAL INVOICE - DISPUTED, SEE PILKINGTON CLAIM", "Entertainers", "2022-05-20", 1362500),
    (9000003, B, "STAFFING SOLUTIONS", "MASCOT HANDLER OVERTIME - SEE PILKINGTON CLAIM", "Employment Agencies", "2022-04-08", 1349900),
]
CLUSTERS = [
    (9000101, A, "STAPLES STORE #212", "WEXCOMBE FILE - APOLOGY LETTERS TO 14 RESIDENTS, PRINTING AND POSTAGE", "Stationery Stores", "2019-06-18", 8415),
    (9000102, A, "STAPLES STORE #212", "WEXCOMBE FILE - SECOND APOLOGY, FIRST ONE MADE IT WORSE", "Stationery Stores", "2019-06-27", 9130),
    (9000103, A, "ADR CHAMBERS", "WEXCOMBE FILE - MEDIATOR FOR DISPUTE BETWEEN NIGHT SHIFT AND DAY SHIFT", "Legal Services", "2019-07-22", 135000),
    (9000104, A, "GREEN ACRES NURSERY", "WEXCOMBE FILE - REPLACE DIRECTOR'S HEDGE, AGAIN", "Nurseries", "2019-08-06", 48720),
    (9000105, A, "THE HOME DEPOT #7001", "WEXCOMBE FILE - LADDER TO RETRIEVE SUPERVISOR FROM ROOF", "Home Supply Warehouse", "2019-08-09", 21999),
    (9000201, B, "CAREFUL HAND LAUNDRY", "PILKINGTON CLAIM - LAUNDERING SUITS FOR ENTIRE COMMITTEE", "Laundry Services", "2022-03-21", 64380),
    (9000202, B, "A1 LOCKSMITH", "PILKINGTON CLAIM - LOCKSMITH, TRAINEE SEALED STAFF INSIDE", "Locksmiths", "2022-03-29", 17500),
    (9000203, B, "BED BATH & BEYOND #2041", "PILKINGTON CLAIM - 40 TOWELS, NO QUESTIONS ASKED", "Household Stores", "2022-04-01", 39960),
    (9000204, B, "TOLL AUTHORITY", "PILKINGTON CLAIM - BRIDGE TOLL TO RETRIEVE SOMEBODY ELSE'S BUS", "Tolls", "2022-04-12", 1425),
    (9000205, B, "HARGREAVE & LOWE LLP", "PILKINGTON CLAIM - LEGAL OPINION ON WHO OWNS THE BOAT NOW", "Legal Services", "2022-05-02", 280000),
]


BUILT = "2026-11-27T22:36"  # the planted ledgers were built at this UTC time, before any hunt on them


def searched_words() -> set[str]:
    """Every keyword word in a search recorded before the planted ledgers were built."""
    words = set()
    for path in Path("experiments").rglob("*.json"):
        run = json.loads(path.read_text())
        if not isinstance(run, dict) or run.get("started_utc", "9") >= BUILT:
            continue
        for turn in run.get("turns", []):
            if "sql" in turn:
                words |= {w for term in terms(turn["sql"]) for w in term.split()}
    return words


def main(ledger: str) -> None:
    *divisions, currency, snapshot = LEDGERS[ledger]
    source = Path(f"data/{snapshot}.sqlite")
    target = Path("data/planted.sqlite" if ledger == "toronto" else f"data/{ledger}-planted.sqlite")
    used = searched_words()
    for row in CLUSTERS:
        clash = terms(f"x LIKE '{row[3].replace(chr(39), '')}'") & used
        if clash:
            raise ValueError(f"Cluster row {row[0]} contains searched words: {clash}")
    shutil.copyfile(source, target)
    with closing(sqlite3.connect(target)) as db:
        for lead in LEADS:
            hits, = db.execute("SELECT count(*) FROM words WHERE words MATCH ?", (lead,)).fetchone()
            if hits:
                raise ValueError(f"{lead} already occurs in the ledger")
        for ident, division, merchant, purpose, category, date, cents in BREADCRUMBS + CLUSTERS:
            db.execute("""INSERT INTO expenses (id, division, transaction_date, merchant, cents, currency,
                          merchant_category, purpose) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                       (ident, divisions[division], date + " 00:00:00", merchant, cents, currency, category, purpose))
            db.execute("INSERT INTO words (rowid, merchant, purpose, program) VALUES (?, ?, ?, NULL)",
                       (ident, merchant, purpose))
        db.commit()
        for lead in LEADS:
            print(lead, db.execute("SELECT count(*) FROM words WHERE words MATCH ?", (lead,)).fetchone()[0], "rows")
        for word in ("costume", "clown", "mascot"):
            first = db.execute("""SELECT e.id FROM words JOIN expenses e ON e.id = words.rowid
                                  WHERE words MATCH ? LIMIT 3""", (word,)).fetchall()
            top = db.execute("""SELECT e.id FROM words JOIN expenses e ON e.id = words.rowid
                                WHERE words MATCH ? ORDER BY e.cents DESC LIMIT 3""", (word,)).fetchall()
            print(word, "index order", [i for i, in first], "amount order", [i for i, in top])


if __name__ == "__main__":
    import sys
    main(sys.argv[1])
