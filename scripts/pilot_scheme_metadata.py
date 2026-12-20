"""Compare quote and passage extraction on three bounded samples, in memory."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.agents import catalogue, metadata_llm as llm, scheme_metadata


def compare(path):
    import pymupdf
    for prefix, acronym in (("33", "PMFBY"), ("26", "JJM"), ("13", "DAP")):
        pdf, = path.glob(prefix + "_*.pdf")
        source = pdf.name
        with pymupdf.open(pdf) as doc:
            rows = [(page.number+1, scheme_metadata.normalize(page.get_text())) for page in doc]
        sample = next(batch for batch in llm.batches(rows)
                      if any("("+acronym+")" in p["text"] for p in batch))
        for mode in ("quotes", "passages"):
            with closing(sqlite3.connect(":memory:")) as db, patch.dict(os.environ, {
                "M3_METADATA_MODE":"llm", "M3_EVIDENCE_MODE":mode
            }):
                db.executescript("CREATE TABLE pages(source,page,body); CREATE TABLE documents(source); CREATE TABLE schemes(name,tags,source);")
                db.executescript(scheme_metadata.SCHEMA)
                model, _ = llm.prepare(db, None)
                db.executemany("INSERT INTO pages VALUES (?,?,?)",
                               [(source,p["page"],p["text"]) for p in sample])
                scheme_metadata.extract(db,source,[(p["page"],p["text"]) for p in sample])
                llm.enrich(db,source,model,{})
                report = dict(document=source, pages=[p["page"] for p in sample], mode=mode,
                              model=model, proposed=sum(len(json.loads(r[0])["items"]) for r in
                                  db.execute("SELECT response FROM metadata_batches")),
                              verified_relationships=db.execute(
                                  "SELECT count(*) FROM (SELECT DISTINCT umbrella,name FROM scheme_evidence)"
                              ).fetchone()[0],
                              passages=db.execute("SELECT count(*) FROM scheme_evidence").fetchone()[0],
                              review=dict(db.execute("SELECT reason,count(*) FROM scheme_review GROUP BY reason")))
                print(json.dumps(report), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true", help="Send samples to OpenAI. Charges apply.")
    parser.add_argument("--corpus-dir", type=Path, default=catalogue.PDFS)
    compare(parser.parse_args().corpus_dir)
