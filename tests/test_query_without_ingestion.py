import asyncio
from unittest.mock import Mock

import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from src.pipeline import pipeline
from src.pipeline.lifecycle import publish_snapshot, publish_unversioned, snapshot_version
from src.pipeline.settings import RagSettings


@pytest.mark.parametrize("strategy", ["semantic", "hybrid"])
@pytest.mark.parametrize("versioned", [True, False])
def test_qdrant_questions_never_ingest(monkeypatch, tmp_path, strategy, versioned):
    rag = RagSettings()
    rag.retrieval.strategy = strategy
    rag.retrieval.rerank_enabled = False
    rag.qdrant.versioned_ingestion_enabled = versioned
    rag.semantic_cache.enabled = False
    rag.semantic_cache.db_path = tmp_path / "cache.db"
    rag.corpus.directory = tmp_path / "absent-pdfs"
    client = QdrantClient(":memory:")
    chunk = pipeline.Chunk("policy#1", "policy", "Eligible families receive support.", [1., 0.])
    publish = publish_snapshot if versioned else publish_unversioned
    publish(client, rag.collection_name(), [chunk], [chunk.vector], {})
    monkeypatch.setattr(pipeline, "get_qdrant_client", lambda _: client)
    monkeypatch.setattr(pipeline, "_use_fake_rag", lambda: True)
    monkeypatch.setattr(pipeline, "embed", lambda text, **kw: [1., 0.])
    scroll = Mock(wraps=client.scroll)
    monkeypatch.setattr(client, "scroll", scroll)

    def no_ingestion(*args, **kwargs):
        pytest.fail("Query attempted corpus ingestion")

    for name in ("get_index", "build_index", "_load_pdf_documents", "_ocr_scan", "embed_batch"):
        monkeypatch.setattr(pipeline, name, no_ingestion)
    try:
        first = asyncio.run(pipeline.ask_rag("Who receives support?", rag_settings=rag))
        assert first.sources == ["policy#1"]
        if versioned:
            assert first.kb_version == snapshot_version([chunk])
            initial_scrolls = scroll.call_count
            repeated = asyncio.run(pipeline.ask_rag("Who is eligible?", rag_settings=rag))
            assert repeated.sources == first.sources
            assert scroll.call_count == initial_scrolls
        updated = pipeline.Chunk("policy#2", "policy", "New applicants receive grants.", [1., 0.])
        publish(client, rag.collection_name(), [updated], [updated.vector], {})
        second = asyncio.run(pipeline.ask_rag("Who receives grants?", rag_settings=rag))
        assert second.sources == ["policy#2"]
        assert second.kb_version != first.kb_version
        if versioned:
            assert scroll.call_count > initial_scrolls
    finally:
        client.close()


@pytest.mark.parametrize("state", ["missing", "empty", "unpublished"])
def test_missing_publication_requests_explicit_ingestion(monkeypatch, state):
    rag = RagSettings()
    client = QdrantClient(":memory:")
    if state != "missing":
        client.create_collection(rag.collection_name(), vectors_config=VectorParams(size=2, distance=Distance.COSINE))
    if state == "unpublished":
        from qdrant_client.models import PointStruct
        client.upsert(rag.collection_name(), [PointStruct(id=1, vector=[1., 0.], payload={
            "chunk_id": "x", "source": "p", "text": "Incomplete", "kb_version": "pending",
            "snapshot_ready": False,
        })])
    monkeypatch.setattr(pipeline, "get_qdrant_client", lambda _: client)
    try:
        with pytest.raises(RuntimeError, match="ingest_qdrant.py"):
            asyncio.run(pipeline.ask_rag("Question?", rag_settings=rag))
    finally:
        client.close()


def test_hybrid_loads_all_published_pages_without_vectors(monkeypatch):
    rag = RagSettings()
    client = QdrantClient(":memory:")
    chunks = [pipeline.Chunk(f"policy#{i}", "policy", f"Provision {i}", [1., 0.])
              for i in range(300)]
    publish_snapshot(client, rag.collection_name(), chunks, [c.vector for c in chunks], {})
    monkeypatch.setattr(pipeline, "get_qdrant_client", lambda _: client)
    try:
        loaded, version = pipeline.load_published_qdrant_index(rag)
        assert {c.chunk_id for c in loaded} == {c.chunk_id for c in chunks}
        assert all(c.vector is None for c in loaded)
        assert version == snapshot_version(chunks)
    finally:
        client.close()


def test_concurrent_questions_share_one_cold_download(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    rag = RagSettings()
    client = QdrantClient(":memory:")
    chunk = pipeline.Chunk("policy#1", "policy", "Eligible families receive support.", [1., 0.])
    publish_snapshot(client, rag.collection_name(), [chunk], [chunk.vector], {})
    monkeypatch.setattr(pipeline, "get_qdrant_client", lambda _: client)
    scroll = Mock(wraps=client.scroll)
    monkeypatch.setattr(client, "scroll", scroll)
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(pipeline.load_published_qdrant_index, [rag] * 4))
        assert all(chunks[0].text == chunk.text for chunks, _ in results)
        assert scroll.call_count == 2  # One snapshot lookup and one payload page.
    finally:
        client.close()
