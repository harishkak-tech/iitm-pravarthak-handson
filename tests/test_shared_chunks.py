"""Shared ingestion, existing-index migration and optional catalogue hints."""
import json
import sqlite3
from contextlib import closing

import pymupdf
import pytest

from src.agents import catalogue, metadata_llm, retrieval, shared_chunks
from src.agents.tools import RetrievalQuery
from src.pipeline import pipeline as p
from src.pipeline.settings import RagSettings


def test_shared_ingestion_and_optional_hints(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setenv("M3_METADATA_MODE", "llm")
    monkeypatch.setenv("M3_EVIDENCE_MODE", "chunks")
    target = tmp_path/"catalogue.db"
    monkeypatch.setattr(catalogue, "DB", target)
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50,60), "Primary scheme: Skills Plan")
        doc.new_page().insert_text((50,60), "The Skills Plan covers training for youth.")
        doc.new_page().insert_text((50,60), "Check the application deadline.")
        doc.save(tmp_path/"jobs.pdf")
    rag = RagSettings()
    published, requests, parses = [], [], []
    parse = p._load_pdf_documents

    def counted(*a, **kw):
        parses.append(1)
        return parse(*a, **kw)

    def publish(chunks, **kw):
        published.extend(chunks)
        return len(chunks)

    def respond(model, raw):
        batch = json.loads(raw)["passages"]
        requests.extend(batch)
        return json.dumps({"items":[dict(name="Skills Plan",level="primary",
                            evidence_ids=[batch[1]["id"]], tags=["youth"])]})

    monkeypatch.setattr(p, "_load_pdf_documents", counted)
    monkeypatch.setattr(p, "embed_batch", lambda texts, **kw: [[1.] for _ in texts])
    monkeypatch.setattr(p, "persist_chunks_to_qdrant", publish)
    monkeypatch.setattr(metadata_llm, "request_batch", respond)
    count, actual_version = p.index_corpus_in_qdrant(
        corpus_dir=tmp_path,catalogue_db=target,rag_settings=rag,return_version=True)
    assert count == 3 and actual_version == p.snapshot_version(published)
    assert len(parses) == 1
    assert [(r["id"],r["text"]) for r in requests] == [(c.chunk_id,c.text) for c in published]
    version = p.snapshot_version(published)
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT passage_id FROM scheme_passages").fetchone()[0] == published[1].chunk_id
    assert published[1].chunk_id in shared_chunks.matched_ids("Skills Plan",version)
    assert not shared_chunks.matched_ids("Skills Plan","obsolete")

    # Normal search returns a deadline passage that is outside the catalogue links.
    calls = []
    def search(*args, **kw):
        calls.append(kw["strategy"])
        return [dict(chunk_id=published[2].chunk_id, text=published[2].text,source="jobs.txt")]
    monkeypatch.setattr(p,"retrieve",search)
    monkeypatch.setattr(p,"rerank_with_cross_encoder",lambda q, hits, **kw: hits)
    for c in published:
        c.metadata["kb_version"] = version
    args = RetrievalQuery(query="deadline",scheme="Skills Plan",strategy="hybrid",rerank=True,top_k=3)
    hits,_ = retrieval.ranked(args,rag,(published,version))
    assert hits[0]["chunk_id"] == published[2].chunk_id and any(h.get("catalogue_hint") for h in hits)
    args.page = 3
    assert len(retrieval.ranked(args,rag,(published,version))[0]) == 1
    args.page = None
    assert len(retrieval.ranked(args,rag,(published,"changed"))[0]) == 1
    assert calls == ["hybrid"]*3


def test_map_only_requires_matching_sources_and_preserves_catalogue(tmp_path, monkeypatch):
    monkeypatch.setenv("M3_METADATA_MODE","local")
    target = tmp_path/"local.db"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50,60),"Primary scheme: Urban Jobs Scheme")
        doc.save(tmp_path/"jobs.pdf")
    catalogue.build(tmp_path,target)
    chunks = [p.Chunk("jobs.txt#page-1-chunk-0","jobs.txt","Primary scheme: Urban Jobs Scheme",None,{"page":1})]
    monkeypatch.setattr(p,"load_published_qdrant_index", lambda cfg: (chunks,"v1"))
    assert shared_chunks.map_only(target,RagSettings()) == (1,1)
    monkeypatch.setattr(shared_chunks,"published",lambda rag: ({"different":[]},"v2"))
    with pytest.raises(ValueError,match="differ"):
        shared_chunks.map_only(target,RagSettings())
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT kb_version FROM scheme_chunks").fetchall() == [("v1",)]
        assert db.execute("SELECT name FROM scheme_metadata").fetchall() == [("Urban Jobs Scheme",)]
