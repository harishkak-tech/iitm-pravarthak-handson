"""Authenticated metadata review queue and decision history."""
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError

from api.web_admin import require_admin
from src.agents import catalogue, metadata_llm, metadata_review as review
from src.agents.scheme_metadata import HINTS

router = APIRouter(prefix="/metadata-review", dependencies=[Depends(require_admin)])


@contextmanager
def snapshot():
    if not catalogue.DB.is_file():
        raise HTTPException(409, "Build the scheme catalogue first.")
    with closing(sqlite3.connect(catalogue.DB.as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='scheme_review'").fetchone():
            raise HTTPException(409, "Rebuild the catalogue to enable metadata review.")
        yield db


@router.get("")
def queue(include_refresh: bool = False):
    with snapshot() as db:
        entries = [{k:v for k,v in row.items() if k not in ("rid","rows","digest")}
                   for row in review.pending(db).values()]
        if include_refresh:
            return {"pending": entries, "refresh": review.latest_refresh(db)}
        return entries


@router.get("/history")
def history(offset: int = Query(default=0, ge=0)):
    with review.ledger(catalogue.DB) as db:
        rows = db.execute("SELECT * FROM decisions ORDER BY id DESC LIMIT 50 OFFSET ?", (offset,))
        return [{**dict(row), "original":json.loads(row["original"])["proposal"],
                 "reason":json.loads(row["original"])["reason"],
                 "correction":json.loads(row["correction"]) if row["correction"] else None}
                for row in rows]


@router.get("/{key}")
def preview(key: str, page: int | None = Query(default=None, ge=1)):
    with snapshot() as db:
        entry = review.pending(db).get(key)
        if not entry:
            raise HTTPException(409, "This item has changed. Refresh the queue.")
        source = entry["source"]
        pages = [r[0] for r in db.execute("SELECT page FROM pages WHERE source=? ORDER BY page", (source,))]
        if page is None:
            page = entry["page"] if entry["page"] in pages else pages[0]
        if page not in pages:
            raise HTTPException(422, "Choose an indexed page.")
        schemes = db.execute("""SELECT umbrella,name,level FROM scheme_metadata
                                WHERE source=? AND level!='reference' ORDER BY umbrella,name""", (source,))
        return dict(source=source,page=page,pages=pages,body=review.page_text(db,source,page),
                    schemes=[dict(row) for row in schemes],proposal=entry["proposal"])


class Decision(BaseModel):
    action: Literal["approve", "reject"]
    item: dict | None = None
    note: str = Field(default="", max_length=1000)


@router.post("/{key}/decision")
def decide(key: str, body: Decision):
    try:
        item = metadata_llm.Item.model_validate(body.item) if body.action == "approve" else None
        review.decide(catalogue.DB,key,"admin",body.action,item,body.note.strip())
    except ValidationError as exc:
        error = exc.errors(include_input=False)[0]
        field = ".".join(map(str,error["loc"])) or "metadata"
        raise HTTPException(422, f"{field}: {error['msg']}") from exc
    except LookupError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except sqlite3.OperationalError as exc:
        raise HTTPException(409, "Catalogue unavailable. Refresh and retry.") from exc
    return {"saved":True}


@router.post("/{key}/reextract")
def reextract(key: str, page: int = Query(ge=1)):
    info = preview(key, page)
    if not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(409, "Configure OPENAI_API_KEY to re-extract a page.")
    payload = dict(source=info["source"], pages=[{"page":page,"text":info["body"]}],
                   known_roots=sorted({s["umbrella"] for s in info["schemes"]}),
                   vocabulary=sorted(HINTS), proposal_to_reconsider=info["proposal"])
    try:
        raw = metadata_llm.request_batch(os.getenv("M3_METADATA_MODEL","gpt-4o-mini"),
                                         json.dumps(payload,ensure_ascii=False))
        batch = metadata_llm.Batch.model_validate_json(raw)
    except Exception as exc:
        raise HTTPException(502, "Re-extraction failed. The pending proposal is unchanged.") from exc
    drafts = []
    for record in batch.items:
        try:
            item = metadata_llm.Item.model_validate(record)
        except ValueError:
            continue
        if (item.page == page and item.evidence in info["body"]
                and metadata_llm.contains(item.evidence,item.name)):
            drafts.append(item)
    return drafts
