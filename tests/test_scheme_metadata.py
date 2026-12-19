from contextlib import closing
import sqlite3

import pymupdf
import pytest

from src.agents.catalogue import build, discover, hierarchy
from src.pipeline import pipeline
from src.pipeline.settings import RagSettings


def write_pdf(path, text):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50, 60), text)
        doc.save(path)


def test_new_scheme_and_refresh(tmp_path):
    target = tmp_path / "metadata.db"
    source = tmp_path / "new.pdf"
    write_pdf(source, "Primary scheme: Green Jobs Scheme\nComponents: Skill Training, Wage Support\n"
                      "Linked schemes: Transit Scheme\nAssistance for urban youth")
    for _ in range(2):
        assert build(tmp_path, target) == 1
    assert [r[0] for r in hierarchy("Green Jobs Scheme", "component", target)] == [
        "Skill Training", "Wage Support"]
    assert hierarchy("Green Jobs Scheme", "reference", target)[0][0] == "Transit Scheme"
    assert any(r[0] == "Green Jobs Scheme" for r in discover(["all"], target)[2])
    assert not discover(["transit"], target)[2]
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT count(*) FROM scheme_metadata").fetchone()[0] == 4
    source.unlink()
    write_pdf(tmp_path / "next.pdf", "Housing Credit Scheme\nComponents:\n- Urban Lending")
    build(tmp_path, target)
    assert not hierarchy("Green Jobs Scheme", "component", target)
    assert hierarchy("Housing Credit Scheme", "component", target)[0][0] == "Urban Lending"


def test_anchored_rules_and_nested_parents(tmp_path):
    target = tmp_path / "test.db"
    write_pdf(tmp_path / "mission.pdf", "Mission Shakti\nSambal and Samarthya\nOne Stop Centre\nPalna\nJanani Suraksha Yojana")
    build(tmp_path, target)
    children = dict((name, parent) for name,parent,*_ in hierarchy("mission shakti", "component", target))
    assert children == {"Sambal": "Mission Shakti", "Samarthya": "Mission Shakti",
                        "One Stop Centre": "Sambal", "Palna": "Samarthya"}
    assert hierarchy("Mission Shakti", "reference", target)[0][0] == "Janani Suraksha Yojana"


def test_ingestion_publication_and_rollback(tmp_path, monkeypatch):
    target = tmp_path / "metadata.db"
    write_pdf(tmp_path / "test.pdf", "Urban Jobs Scheme\nComponents: Travel Grants")
    monkeypatch.setattr(pipeline, "get_index", lambda *args, **kwargs: ["chunk"])
    monkeypatch.setattr(pipeline, "persist_chunks_to_qdrant", lambda chunks, **kwargs: len(chunks))
    kwargs = dict(corpus_dir=tmp_path, catalogue_db=target, rag_settings=RagSettings())
    assert pipeline.index_corpus_in_qdrant(**kwargs) == 1
    assert hierarchy("Urban Jobs Scheme", "component", target)
    before = target.read_bytes()
    write_pdf(tmp_path / "second.pdf", "New Skills Programme")

    def fail(*args, **kwargs):
        raise RuntimeError("Qdrant unavailable")

    monkeypatch.setattr(pipeline, "persist_chunks_to_qdrant", fail)
    with pytest.raises(RuntimeError, match="Qdrant unavailable"):
        pipeline.index_corpus_in_qdrant(**kwargs)
    assert target.read_bytes() == before
    (tmp_path / "second.pdf").write_bytes(b"broken")
    with pytest.raises(pymupdf.FileDataError):
        build(tmp_path, target)
    assert target.read_bytes() == before
