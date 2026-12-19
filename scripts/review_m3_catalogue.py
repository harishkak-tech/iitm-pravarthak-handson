"""Export possible programme mentions for a human reviewer. Never auto-tag them."""
import csv
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.agents.catalogue import DB


def export(target):
    db = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    try:
        with target.open("w", encoding="utf-8", newline="") as stream:
            out = csv.writer(stream, delimiter="\t")
            out.writerow(["document", "catalogue_entries", "candidate_mention", "pages"])
            for source, in db.execute("SELECT source FROM documents ORDER BY source"):
                entries = [r[0] for r in db.execute("SELECT name FROM schemes WHERE source=?", (source,))]
                mentions = {}
                for page, name in db.execute(
                    "SELECT page,name FROM candidate_mentions WHERE source=? ORDER BY page", (source,)
                ):
                    mentions.setdefault(name, []).append(str(page))
                for name, pages in sorted(mentions.items()) or [("", [])]:
                    out.writerow([source, ", ".join(entries), name, ", ".join(pages)])
    finally:
        db.close()


if __name__ == "__main__":
    export(Path("m3-review.tsv"))
