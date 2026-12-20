"""Versioned retrieval hints. The catalogue is never a search allowlist."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import re
import sqlite3

from .scheme_metadata import normalize


def group(chunks):
    result = defaultdict(list)
    for c in chunks:
        match = re.search(r"#page-(\d+)-chunk-(\d+)$", c.chunk_id)
        if not match:
            raise ValueError("Missing page identity for chunk " + c.chunk_id)
        result[Path(c.source).stem].append((int(match[1]), int(match[2]), c))
    for values in result.values():
        values.sort(key=lambda row: row[:2])
    return result


def chunk_batches(rows):
    batch, size = [], 0
    for page, _, chunk in rows:
        if batch and (size + len(chunk.text) > 12000 or len(batch) >= 80):
            yield batch
            batch, size = [], 0
        batch.append(dict(id=chunk.chunk_id, page=page, text=chunk.text))
        size += len(chunk.text)
    if batch:
        yield batch


def map_evidence(db, grouped, version):
    """Store links for unambiguous spans only, including spans split across chunks."""
    db.execute("""CREATE TABLE IF NOT EXISTS scheme_chunks(
        kb_version TEXT, source TEXT, umbrella TEXT, name TEXT, level TEXT,
        parent TEXT, chunk_id TEXT, page INTEGER,
        PRIMARY KEY(kb_version,source,umbrella,name,chunk_id))""")
    db.execute("CREATE INDEX IF NOT EXISTS scheme_chunks_name ON scheme_chunks(name COLLATE NOCASE)")
    db.execute("DELETE FROM scheme_chunks")
    linked = total = 0
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for source, in db.execute("SELECT source FROM documents"):
        pages = dict(db.execute("SELECT page,body FROM pages WHERE source=?", (source,)))
        spans = defaultdict(list)
        chunks = {}
        for page, _, chunk in grouped.get(Path(source).stem, []):
            chunks[chunk.chunk_id] = (page, normalize(chunk.text))
            body = pages.get(page, "")
            text = normalize(chunk.text)
            section = normalize(chunk.metadata.get("section_path", ""))
            if section and text.startswith(section+" "):
                text = text[len(section):].strip()
            start = body.find(text)
            if text and start >= 0 and body.rfind(text) == start:
                spans[page].append((start, start+len(text), chunk.chunk_id))
        for root, name, level, parent, page, evidence, method in db.execute(
                "SELECT umbrella,name,level,parent,page,evidence,method FROM scheme_metadata WHERE source=?", (source,)):
            total += 1
            citations = {(page, evidence)}
            if "scheme_evidence" in tables and method != "manual":
                citations.update(db.execute("SELECT page,evidence FROM scheme_evidence WHERE source=? AND umbrella=? AND name=?",
                                            (source,root,name)))
            ids = set()
            if "scheme_passages" in tables and method != "manual":
                # Preserve explicitly selected IDs even when a phrase occurs twice.
                for cid, number, quote in db.execute("""
                        SELECT passage_id,page,evidence FROM scheme_passages
                        WHERE source=? AND umbrella=? AND name=? AND level=? AND parent IS ?""",
                        (source, root, name, level, parent)):
                    if (cid in chunks and chunks[cid][0] == number
                            and normalize(quote) in chunks[cid][1]):
                        ids.add((cid, number))
            for number, quote in citations:
                body = pages.get(number, "")
                quote = normalize(quote)
                start = body.find(quote)
                if not quote or start < 0 or body.rfind(quote) != start:
                    continue
                stop = start + len(quote)
                for left,right,cid in spans[number]:
                    if min(right,stop)-max(left,start) >= min(24,len(quote)):
                        ids.add((cid,number))
            linked += bool(ids)
            db.executemany("INSERT INTO scheme_chunks VALUES (?,?,?,?,?,?,?,?)",
                           [(version,source,root,name,level,parent,cid,n) for cid,n in ids])
    return linked, total


def published(rag):
    from src.pipeline import pipeline as p
    if not rag.retrieval.use_qdrant or not rag.qdrant.versioned_ingestion_enabled:
        raise ValueError("Mapping the published index requires versioned Qdrant retrieval.")
    cfg = rag.model_copy(deep=True)
    cfg.retrieval.strategy = "hybrid"
    chunks, version = p.load_published_qdrant_index(cfg)
    if not chunks or not version:
        raise ValueError("No published chunk snapshot found.")
    return group(chunks), version


def map_only(target, rag):
    from .metadata_review import ledger
    if not target.is_file():
        raise FileNotFoundError(target)
    grouped, version = published(rag)
    with ledger(target), closing(sqlite3.connect(target)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        sources = {Path(row[0]).stem for row in db.execute("SELECT source FROM documents")}
        if sources != set(grouped):
            raise ValueError("Published documents differ from the catalogue. Check corpus and collection.")
        return map_evidence(db, grouped, version)


def matched_ids(name, version):
    from .catalogue import DB
    if not version or not DB.is_file():
        return set()
    try:
        with closing(sqlite3.connect(DB.as_uri()+"?mode=ro", uri=True, timeout=.2)) as db:
            return {r[0] for r in db.execute("""
                SELECT c.chunk_id FROM scheme_chunks c JOIN scheme_metadata m
                ON (c.source,c.umbrella,c.name)=(m.source,m.umbrella,m.name)
                WHERE c.kb_version=? AND (c.name=? COLLATE NOCASE OR EXISTS (
                    SELECT 1 FROM scheme_aliases a WHERE a.name=c.name AND a.source=c.source
                    AND a.alias=? COLLATE NOCASE)) AND m.level=c.level
                AND m.parent IS c.parent AND (m.method!='manual' OR m.page=c.page)
                """, (version,name,name))}
    except sqlite3.Error:
        return set()
