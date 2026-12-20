"""Manual decisions survive replacement of the generated catalogue."""
import hashlib
import json
import sqlite3
import time
from contextlib import closing, contextmanager

from .metadata_llm import Item, contains
from .scheme_metadata import normalize


@contextmanager
def ledger(target):
    path = target.with_name(target.name + ".reviews.db")
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("""CREATE TABLE IF NOT EXISTS decisions(
            id INTEGER PRIMARY KEY, key TEXT, source TEXT, digest TEXT, created REAL,
            reviewer TEXT, action TEXT, original TEXT, correction TEXT, note TEXT)""")
        # Serialize final publication and review writes across API and CLI processes.
        db.execute("BEGIN IMMEDIATE")
        yield db


def decided_proposals(target):
    """Prevent cached, previously reviewed proposals from becoming new automatic records."""
    if not target.with_name(target.name + ".reviews.db").is_file():
        return set()
    with ledger(target) as db:
        return {(source, digest, json.dumps(json.loads(original)["proposal"], sort_keys=True))
                for source, digest, original in db.execute("SELECT source,digest,original FROM decisions")}


def pending(db):
    rows = db.execute("""SELECT r.rowid AS rid, r.source,d.digest,r.page,r.reason,r.proposal
                          FROM scheme_review r JOIN documents d ON r.source=d.source
                          ORDER BY r.source,r.page,r.rowid""")
    result = {}
    for row in rows:
        entry = dict(row)
        entry["proposal"] = json.loads(entry["proposal"])
        raw = json.dumps({k:v for k,v in entry.items() if k != "rid"}, sort_keys=True)
        key = hashlib.sha256(raw.encode()).hexdigest()
        result.setdefault(key, {**entry, "id":key, "rows":[]})["rows"].append(row["rid"])
    return result


def _previous_keys(target):
    """Only compare identities. Never copy unanswered proposals into a new build."""
    if not target.is_file() or not target.stat().st_size:
        return set()
    with closing(sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scheme_review'").fetchone():
            return set()
        return set(pending(db))


def latest_refresh(db):
    """Older catalogues remain readable until their next successful rebuild."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_refresh'").fetchone():
        return None
    published, cleared, recurring, added = db.execute(
        "SELECT published, cleared, recurring, added FROM review_refresh"
    ).fetchone()
    return dict(published=published, cleared=cleared, recurring=recurring, added=added)


def page_text(db, source, page):
    row = db.execute("SELECT body FROM pages WHERE source=? AND page=?", (source,page)).fetchone()
    if not row:
        raise ValueError("Select an indexed page in this document.")
    return row[0]


def validate(db, source, item):
    item.evidence = normalize(item.evidence)
    if item.evidence not in page_text(db, source, item.page) or not contains(item.evidence, item.name):
        raise ValueError("Use a verbatim passage from this page containing the scheme name.")
    if any(not 2 <= len(a) <= 160 or not contains(item.evidence, a) for a in item.aliases):
        raise ValueError("Every alias must occur in the evidence.")
    if item.level == "primary":
        if item.parent or item.umbrella not in (None, item.name):
            raise ValueError("A primary scheme cannot have a different umbrella or a parent.")
        item.umbrella = item.name
    else:
        item.parent = item.parent or item.umbrella
        parents = dict(db.execute("""SELECT name,parent FROM scheme_metadata
             WHERE source=? AND umbrella=? AND level!='reference'""", (source,item.umbrella)))
        if item.umbrella not in parents or item.parent not in parents:
            raise ValueError("Choose an existing umbrella and parent from this document.")
        cursor, visited = item.parent, {item.name.casefold()}
        while cursor:
            if cursor.casefold() in visited:
                raise ValueError("This relationship would create a cycle.")
            visited.add(cursor.casefold())
            cursor = parents.get(cursor)
        if item.level == "reference" and item.name in parents.values():
            raise ValueError("A parent with children cannot become a reference.")
    return item


def publish(db, source, item):
    validate(db, source, item)
    db.execute("INSERT OR IGNORE INTO entities VALUES (?)", (item.name,))
    db.execute("""INSERT INTO scheme_metadata
        (source,umbrella,parent,name,level,page,evidence,method,tags,review_required)
        VALUES (?,?,?,?,?,?,?,'manual',?,0)
        ON CONFLICT(source,umbrella,name) DO UPDATE SET
        parent=excluded.parent,level=excluded.level,page=excluded.page,evidence=excluded.evidence,
        method='manual',tags=excluded.tags,review_required=0""",
        (source,item.umbrella,item.parent,item.name,item.level,item.page,item.evidence,
         " ".join(dict.fromkeys(item.tags)).lower()))
    # Mapping may predate a corrected page or relationship. Resume ordinary search
    # for this row until the next mapping refresh.
    if any(db.execute(f"SELECT 1 FROM {schema}.sqlite_master WHERE type='table' AND name='scheme_chunks'").fetchone()
           for schema in ("main", "catalogue") if schema in {r[1] for r in db.execute("PRAGMA database_list")}):
        db.execute("DELETE FROM scheme_chunks WHERE source=? AND umbrella=? AND name=?",
                   (source, item.umbrella, item.name))
    db.execute("DELETE FROM scheme_aliases WHERE source=? AND name=?", (source,item.name))
    for alias in item.aliases:
        db.execute("INSERT OR IGNORE INTO scheme_aliases VALUES (?,?,?,?,?)",
                   (item.name,alias,source,item.page,item.evidence))


def remove(db, entry):
    db.executemany("DELETE FROM scheme_review WHERE rowid=?", [(i,) for i in entry["rows"]])


def decide(target, key, reviewer, action, item, note):
    with ledger(target) as db:
        if not target.is_file():
            raise ValueError("Build the catalogue first.")
        db.execute("ATTACH DATABASE ? AS catalogue", (str(target),))
        entry = pending(db).get(key)
        if not entry:
            raise LookupError("Proposal changed or already reviewed. Refresh the queue.")
        if action == "approve":
            if item is None:
                raise ValueError("A corrected scheme is required.")
            publish(db, entry["source"], item)
        elif action != "reject":
            raise ValueError("Unknown action.")
        remove(db, entry)
        db.execute("""INSERT INTO decisions
            (key,source,digest,created,reviewer,action,original,correction,note)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (key,entry["source"],entry["digest"],time.time(),reviewer,action,
             json.dumps(entry),item.model_dump_json() if action=="approve" else None,note))


def replace(staged, target):
    """Apply decisions to the completed snapshot under the same lock as approvals."""
    with ledger(target) as audit:
        previous = _previous_keys(target)
        with closing(sqlite3.connect(staged)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            documents = dict(db.execute("SELECT source,digest FROM documents"))
            resolved = set()
            for decision in audit.execute("SELECT * FROM decisions ORDER BY id"):
                source = decision["source"]
                if documents.get(source) != decision["digest"]:
                    continue
                resolved.add(decision["key"])
                if decision["action"] == "approve":
                    item = Item.model_validate_json(decision["correction"])
                    try:
                        publish(db, source, item)
                    except ValueError as exc:
                        db.execute("INSERT INTO scheme_review VALUES (?,?,?,?)",
                                   (source,item.page,"Recheck correction: "+str(exc),decision["correction"]))
            # Apply decisions after replay so previously resolved rechecks also stay closed.
            queue = pending(db)
            for key in resolved.intersection(queue):
                remove(db, queue.pop(key))
            current = set(queue)
            db.execute("""CREATE TABLE review_refresh(
                published REAL, cleared INTEGER, recurring INTEGER, added INTEGER)""")
            db.execute("INSERT INTO review_refresh VALUES (?,?,?,?)", (
                time.time(), len(previous - current), len(previous & current), len(current - previous)
            ))
        # Publishing replaces the entire previous queue, only after the new one is ready.
        staged.replace(target)
