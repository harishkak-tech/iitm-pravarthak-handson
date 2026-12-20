from contextlib import closing
import sqlite3

import pymupdf
import pytest

from src.agents.catalogue import build, discover, hierarchy
from src.pipeline import pipeline
from src.pipeline.settings import RagSettings


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("M3_METADATA_MODE", "local")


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


def test_model_enrichment_cache_and_rollback(tmp_path, monkeypatch):
    import json
    from src.agents import metadata_llm
    monkeypatch.setenv("M3_METADATA_MODE", "llm")
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    target = tmp_path / "metadata.db"
    write_pdf(tmp_path / "jobs.pdf", "Urban Jobs Scheme (UJS) for urban youth\n"
              "Training Track is a component of Urban Jobs Scheme\nLinked to PM Vishwakarma")
    calls = []

    def respond(model, payload):
        calls.append(payload)
        return json.dumps({"items": [
            dict(name="Urban Jobs Scheme", aliases=["UJS", "Fabricated"], level="primary", page=1,
                 evidence="Urban Jobs Scheme (UJS) for urban youth"),
            dict(name="Training Track", umbrella="UJS", level="component", page=1,
                 aliases=None, tags=None,
                 evidence="Training Track is a component of Urban Jobs Scheme"),
            dict(name="PM Vishwakarma", umbrella="Urban Jobs Scheme", level="reference", page=1,
                 evidence="Linked to PM Vishwakarma"),
            dict(name="Fake Scheme", level="primary", page=1, evidence="Fake Scheme")
        ]})
    monkeypatch.setattr(metadata_llm, "request_batch", respond)
    for _ in range(2):
        build(tmp_path, target)
    assert len(calls) == 1
    assert hierarchy("UJS", "reference", target)[0][0] == "PM Vishwakarma"
    assert hierarchy("UJS", "component", target)[0][0] == "Training Track"
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT alias FROM scheme_aliases").fetchall() == [("UJS",)]
        assert db.execute("SELECT count(*) FROM scheme_review").fetchone()[0] == 1
        assert not db.execute("SELECT name FROM entities WHERE name='Fake Scheme'").fetchall()
    before = target.read_bytes()
    monkeypatch.setenv("M3_METADATA_MODEL", "different")
    monkeypatch.setattr(metadata_llm, "request_batch", lambda *args: "broken")
    with pytest.raises(ValueError):
        build(tmp_path, target)
    assert target.read_bytes() == before

def test_oci_level_validation_and_resume(tmp_path, monkeypatch):
    import json
    from src.agents import metadata_llm
    monkeypatch.setenv("M3_METADATA_MODE", "llm")
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    schema = metadata_llm.response_format()["json_schema"]
    assert schema["strict"]
    item = schema["schema"]["properties"]["items"]["items"]
    assert item["properties"]["level"]["enum"] == ["primary", "component", "reference"]
    assert set(item["required"]) == set(item["properties"])
    target = tmp_path / "catalogue.db"
    for name in ("first", "second"):
        write_pdf(tmp_path / (name + ".pdf"), "Example Jobs Plan includes Training Grants")
    calls = []

    def respond(model, payload):
        calls.append(json.loads(payload)["source"])
        if len(calls) == 2:
            raise TimeoutError("interrupted")
        return json.dumps({"items": [
            dict(name="Training Grants", level="sub-scheme", umbrella="Example Jobs Plan",
                 evidence="Training Grants", page=1, aliases=None, tags=None),
            dict(name="Something", level="unknown", evidence="Something", page=1),
            dict(name="Example Jobs Plan", level="umbrella", evidence="Example Jobs Plan", page=1),
            dict(name="Training Grants", level="umbrella", parent="Example Jobs Plan",
                 evidence="Training Grants", page=1)
        ]})

    monkeypatch.setattr(metadata_llm, "request_batch", respond)
    with pytest.raises(TimeoutError):
        build(tmp_path, target)
    assert not target.exists()
    build(tmp_path, target)
    assert calls == ["first.pdf", "second.pdf", "second.pdf"]
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT DISTINCT name FROM primary_schemes").fetchall() == [("Example Jobs Plan",)]
        assert db.execute("SELECT count(*) FROM scheme_components").fetchone()[0] == 2
        assert dict(db.execute("SELECT reason,count(*) FROM scheme_review GROUP BY reason")) == {
            "invalid fields: level": 2, "ambiguous primary relationship": 2}


def test_document_reconciliation_reuses_cache_and_keeps_passages(tmp_path, monkeypatch):
    import json
    from src.agents import metadata_llm
    monkeypatch.setenv("M3_METADATA_MODE", "llm")
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    target = tmp_path / "test.db"
    name = "Urban Jobs Scheme"
    pages = ["UJS supports urban youth.", "Urban Jobs Scheme (UJS)",
             "UJS offers paid training - for women.", "Training Track is part of UJS."]
    with pymupdf.open() as doc:
        for text in pages:
            doc.new_page().insert_text((50, 60), text)
        doc.save(tmp_path / "jobs.pdf")
    monkeypatch.setattr(metadata_llm, "batches", lambda rows: (
        [dict(page=n, text=text)] for n, text in rows))
    calls = []

    def respond(model, payload):
        page = json.loads(payload)["pages"][0]["page"]
        calls.append(page)
        items = {
            1: [dict(name=name, level="primary", page=1, evidence=pages[0], tags=["youth"])],
            2: [],
            3: [dict(name=name, level="primary", page=1,
                     evidence="UJS offers PAID training \u2013 for women.", tags=["women"])],
            4: [dict(name="Training Track", level="component", page=4, umbrella="UJS",
                     evidence=pages[3])],
        }
        return json.dumps({"items": items[page]})

    monkeypatch.setattr(metadata_llm, "request_batch", respond)
    for _ in range(2):
        build(tmp_path, target)
    assert calls == [1, 2, 3, 4]
    assert hierarchy("UJS", "component", target)[0][0] == "Training Track"
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT count(*) FROM scheme_review").fetchone() == (0,)
        assert db.execute("SELECT page,evidence FROM scheme_aliases WHERE alias='UJS'").fetchall() == [(2,pages[1])]
        assert db.execute("SELECT page,evidence FROM scheme_evidence WHERE name=? ORDER BY page",
                          (name,)).fetchall() == [(1,pages[0]),(3,pages[2])]
        tags, = db.execute("SELECT tags FROM scheme_metadata WHERE name=?", (name,)).fetchall()
        assert {"women","youth"} <= set(tags[0].split())


def test_recovery_rejects_ambiguous_or_unsupported_evidence():
    from src.agents.metadata_llm import Item
    from src.agents.metadata_evidence import DocumentEvidence
    name = "Urban Jobs Scheme"
    quote = "UJS provides training worth 5000."
    item = Item(name=name, level="primary", page=2, evidence=quote)
    pages = [(1, name + " (UJS)"), (2, quote)]
    doc = DocumentEvidence(pages, [name], {})
    assert doc.recover(item).evidence == quote
    assert doc.recover(item.model_copy(update={"evidence": quote.replace("5000","500")})) is None
    assert doc.recover(item.model_copy(update={"evidence": "UJS offers free training."})) is None
    other = "Union Jobs Scheme"
    ambiguous = DocumentEvidence(pages + [(3, other+" (UJS)")], [name,other], {})
    assert ambiguous.recover(item) is None
    repeated = DocumentEvidence(pages + [(3,quote)], [name], {})
    assert repeated.recover(item.model_copy(update={"page":1})) is None
    assert DocumentEvidence([(1,quote)], [name], {}).recover(item) is None

def test_passage_extraction_and_cache_isolation(tmp_path, monkeypatch):
    import json
    from src.agents import metadata_llm as llm
    monkeypatch.setenv("M3_METADATA_MODE", "llm")
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    target = tmp_path / "passages.db"
    with pymupdf.open() as doc:
        for text in ["Primary scheme: Skills Plan", "Skills Plan offers Training Track to youth.",
                     "Skills Plan offers Training Track to women.", "Unrelated page."]:
            doc.new_page().insert_text((50,60), text)
        doc.save(tmp_path / "skills.pdf")
    calls = []

    def respond(model, payload):
        data = json.loads(payload)
        calls.append(data)
        if "pages" in data:
            return '{"items":[]}'
        ids = [p["id"] for p in data["passages"]]
        schema = llm.response_format(ids)["json_schema"]["schema"]["properties"]["items"]["items"]
        assert schema["properties"]["evidence_ids"]["items"]["enum"] == ids
        assert "page" not in schema["properties"] and "evidence" not in schema["properties"]
        common = dict(name="Training Track", level="component", umbrella="Skills Plan",
                      parent="Skills Plan", tags=["youth","women"], aliases=[])
        return json.dumps({"items":[
            dict(common, evidence_ids=[ids[1],ids[2],ids[1],ids[3]]),
            dict(common, name="Invented", evidence_ids=[ids[0],ids[3]]),
            dict(common, name="Missing", evidence_ids=["P999-0"]),
            dict(common, name="Skills Plan", level="reference", evidence_ids=[ids[0]])]})

    monkeypatch.setattr(llm,"request_batch",respond)
    for mode in ("quotes","passages","passages"):
        monkeypatch.setenv("M3_EVIDENCE_MODE", mode)
        build(tmp_path,target)
    assert len(calls) == 2
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT name FROM scheme_components").fetchall() == [("Training Track",)]
        assert db.execute("SELECT page,passage_id FROM scheme_passages ORDER BY page").fetchall() == [
            (2,"P2-0"), (3,"P3-0")]
        assert db.execute("SELECT count(*) FROM scheme_passages s JOIN pages p USING(source,page) WHERE instr(p.body,s.evidence)>0").fetchone() == (2,)
        assert dict(db.execute("SELECT reason,count(*) FROM scheme_review GROUP BY reason")) == {
            "unknown passage ID":1, "name absent from passage":1}
        assert dict(db.execute("SELECT reason,count(*) FROM passage_notes GROUP BY reason")) == {
            "name absent from passage":3,"existing primary mention":1}
