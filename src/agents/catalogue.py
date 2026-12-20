"""Build an independent page index from the searchable PDFs, without changing Qdrant."""
import hashlib
import os
import csv
import sqlite3
import argparse
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from . import metadata_llm, metadata_review, shared_chunks
from .scheme_metadata import SCHEMA, extract, normalize

ROOT = Path(__file__).resolve().parents[2]
PDFS = ROOT / "docs/searchable_pdfs/official_policy_pdfs"
DB = ROOT / "data/m3_catalogue.db"


@contextmanager
def staged_catalogue(directory=PDFS, target=DB, *, corpus_settings=None, chunks=None, documents=None):
    import pymupdf

    directory, target = Path(directory), Path(target)
    if target.suffix.lower() not in (".db", ".sqlite", ".sqlite3"):
        raise ValueError("Use a dedicated SQLite catalogue path")
    if target.exists() and target.stat().st_size:
        with closing(sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)) as existing:
            tables = {row[0] for row in existing.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables and not {"documents", "pages", "schemes"}.issubset(tables):
                raise ValueError("Refusing to replace an unrelated SQLite database")
    files = sorted(directory.glob(corpus_settings.file_glob if corpus_settings else "*.pdf"))
    if not files:
        raise ValueError("No searchable PDFs found")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        path = Path(tmp) / "pages.db"
        db = sqlite3.connect(path)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("CREATE VIRTUAL TABLE pages USING fts5(source UNINDEXED, page UNINDEXED, body)")
            db.execute("CREATE TABLE documents(source TEXT PRIMARY KEY, digest TEXT)")
            db.execute("CREATE TABLE schemes(name TEXT PRIMARY KEY, source TEXT, page INTEGER, tags TEXT)")
            db.executescript(SCHEMA)
            model, cached = metadata_llm.prepare(db, target)
            shared = model and os.getenv("M3_EVIDENCE_MODE") == "chunks"
            grouped = None
            if shared:
                from src.pipeline import pipeline as p
                if chunks is None:
                    from src.settings_store import load_settings
                    rag = load_settings().rag
                    documents = p._load_pdf_documents(directory, corpus_settings=corpus_settings or rag.corpus)
                    chunks = p.chunk_corpus(directory, chunking=rag.chunking, metadata=rag.metadata,
                                            corpus_settings=corpus_settings or rag.corpus, embedding=rag.embedding,
                                            documents=documents)
                grouped = shared_chunks.group(chunks)
                version = p.snapshot_version(chunks)
                if set(grouped) != {file.stem for file in files}:
                    raise ValueError("Chunk source files and catalogue PDFs differ.")
            if documents is None and corpus_settings and corpus_settings.ocr_fallback_enabled:
                from src.pipeline.pipeline import _load_pdf_documents
                documents = _load_pdf_documents(directory, corpus_settings=corpus_settings)
            parsed = {Path(d["id"]).stem: d["pages"] for d in documents} if documents is not None else None
            decided = metadata_review.decided_proposals(target) if model else set()
            checkpoint = metadata_llm.resume(target, cached) if model else None
            with (ROOT / "data/m3_schemes.tsv").open(encoding="utf8") as stream:
                seeds = list(csv.DictReader(stream, delimiter="\t"))
            for file in files:
                lines = []
                digest = hashlib.sha256(file.read_bytes()).hexdigest()
                db.execute("INSERT INTO documents VALUES (?,?)", (file.name, digest))
                if parsed is None:
                    with pymupdf.open(file) as doc:
                        pages = [(p.number + 1, p.get_text()) for p in doc]
                else:
                    pages = [(p["number"], p["text"]) for p in parsed.get(file.stem, [])]
                for number, text in pages:
                    body = normalize(text)
                    if body:
                        lines.extend((number, normalize(line)) for line in text.splitlines() if line.strip())
                        db.execute("INSERT INTO pages VALUES (?,?,?)", (file.name, number, body))
                for row in seeds:
                    if not file.name.startswith(row["doc"] + "_"):
                        continue
                    anchor = db.execute("SELECT body FROM pages WHERE source=? AND page=?",
                                        (file.name, int(row["page"]))).fetchone()
                    if anchor and row["anchor"] in anchor[0].lower():
                        db.execute("INSERT OR IGNORE INTO schemes VALUES (?,?,?,?)",
                                   (row["name"], file.name, row["page"], row["tags"]))
                if lines:
                    extract(db, file.name, lines)
                    if model:
                        reviewed = {raw for source, sha, raw in decided if (source, sha) == (file.name, digest)}
                        metadata_llm.enrich(db, file.name, model, cached, checkpoint, reviewed=reviewed,
                                            chunk_rows=grouped[file.stem] if grouped else None)
            count = db.execute("SELECT count(DISTINCT source) FROM pages").fetchone()[0]
            if count != len(files):
                raise ValueError("At least one PDF has no extractable text")
            if grouped:
                shared_chunks.map_evidence(db, grouped, version)
            db.commit()
        finally:
            db.close()
        yield count
        metadata_review.replace(path, target)
        if checkpoint:
            with closing(sqlite3.connect(checkpoint)) as progress, progress:
                progress.execute("DELETE FROM completed_batches")


def build(directory=PDFS, target=DB, *, corpus_settings=None):
    with staged_catalogue(directory, target, corpus_settings=corpus_settings) as count:
        pass
    return count


def discover(terms, path=DB):
    if not path.is_file():
        raise FileNotFoundError("Build the catalogue first")
    query = " AND ".join('"' + term + '"' for term in terms)
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        total = db.execute("SELECT count(*) FROM documents").fetchone()[0]
        records = db.execute("""
            SELECT name,source,page,tags FROM schemes
            UNION ALL
            SELECT m.name,m.source,m.page,m.tags FROM scheme_metadata m
            WHERE m.level!='reference' AND NOT EXISTS (
              SELECT 1 FROM schemes s WHERE s.source=m.source
              AND (s.name=m.name OR s.name LIKE '% / ' || m.name OR s.name LIKE m.name || ' %'))
            ORDER BY name,source
        """).fetchall()
        matches = [(name,source,page,tags) for name,source,page,tags in records
                   if terms == ["all"] or set(terms).issubset(tags.split())]
        rows = [] if terms == ["all"] else db.execute("""SELECT source,page,snippet(pages,2,'','',' ... ',36)
                            FROM pages WHERE pages MATCH ? ORDER BY rank,source,page""", (query,))
        hits = {}
        for source, page, snippet in rows:
            hits.setdefault(source, (page, snippet))
        return total, hits, matches
    finally:
        db.close()


def hierarchy(umbrella, level, path=DB):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='scheme_aliases'").fetchone():
            names = db.execute("SELECT DISTINCT name FROM scheme_aliases WHERE alias=?", (umbrella,)).fetchall()
            if len(names) == 1:
                umbrella = names[0][0]
        return db.execute("""
            SELECT name,parent,source,page FROM scheme_metadata
            WHERE umbrella=? COLLATE NOCASE AND level=?
            ORDER BY parent,name,source
        """, (umbrella,level)).fetchall()


def main():
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", type=Path)
    parser.add_argument("--db", type=Path, default=DB)
    parser.add_argument("--export", type=Path, help="Optional UTF-8 .tsv relationship report")
    parser.add_argument("--map-only", action="store_true", help="Link existing catalogue evidence to published Qdrant chunks without extraction")
    args = parser.parse_args()
    if args.export and args.export.suffix.lower() != ".tsv":
        parser.error("--export requires a .tsv report path")
    from src.settings_store import load_settings
    rag = load_settings().rag
    if args.map_only:
        if args.export or args.corpus_dir:
            parser.error("--map-only uses the existing catalogue and published collection only")
        linked, total = shared_chunks.map_only(args.db, rag)
        print(f"Mapped {linked} of {total} catalogue records. Unmapped: {total-linked}.")
        return
    settings = rag.corpus
    count = build(args.corpus_dir or settings.directory, args.db, corpus_settings=settings)
    print(f"Indexed {count} documents into {args.db}")
    db = sqlite3.connect(args.db)
    try:
        if args.export:
            rows = db.execute("""SELECT umbrella,level,parent,name,source,page,method,tags,
                                 review_required,evidence FROM scheme_metadata
                                 ORDER BY umbrella,source,level,parent,name""")
            with args.export.open("w", encoding="utf8", newline="") as stream:
                writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
                writer.writerow([col[0] for col in rows.description])
                for row in rows:
                    writer.writerow(["'" + x if isinstance(x,str) and x.startswith(("=", "+", "-", "@"))
                                     else x for x in row])
        for level, count in db.execute("SELECT level,count(*) FROM scheme_metadata GROUP BY level"):
            print(f"{level}: {count}")
        for table in ("metadata_batches", "scheme_aliases", "scheme_review", "scheme_passages", "passage_notes"):
            print(table, db.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
        refresh = metadata_review.latest_refresh(db)
        if refresh:
            print(f"Pending proposals after rebuild: {refresh['cleared']} cleared, "
                  f"{refresh['recurring']} flagged again, {refresh['added']} new")
        for source, in db.execute("SELECT source FROM documents EXCEPT SELECT source FROM primary_schemes"):
            print("Needs primary review:", source)
    finally:
        db.close()


if __name__ == "__main__":
    main()
