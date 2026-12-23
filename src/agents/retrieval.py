"""Evidence-only M3 retrieval and citation-checked synthesis with bounded replanning."""
import asyncio
from itertools import zip_longest
import json
from time import perf_counter

from src import retrieval_trace as audit
from src.agent_prompts import SYNTHESIS_GUIDANCE
from .injection_defence import guard_evidence, safe
from .tools import Result


def load_index(rag, strategy):
    from src.pipeline import pipeline as p
    if rag.retrieval.use_qdrant:
        # Semantic-only Qdrant reads may return just a version. Hybrid and
        # BM25 need the full text even when the saved M2 setting is semantic.
        config = rag.model_copy(deep=True)
        config.retrieval.strategy = "semantic" if strategy == "semantic" else "hybrid"
        chunks, version = p.load_published_qdrant_index(config)
    else:
        chunks = p.get_index(rag.corpus.directory, chunking=rag.chunking, metadata=rag.metadata,
                             corpus_settings=rag.corpus, embedding=rag.embedding,
                             detect_corpus_changes=rag.corpus_change_detection_enabled)
        version = p.snapshot_version(chunks)
    return [p.Chunk(c.chunk_id, c.source, c.text, c.vector,
                    {**c.metadata, "kb_version": version}) for c in chunks], version


def lexical_hits(query, subset, limit, *, match_compounds=False):
    from src.pipeline import pipeline as p
    scores = p.bm25_scores(query, subset, match_compounds=match_compounds) if subset else []
    ranked_chunks = sorted(zip(scores, subset), key=lambda pair: pair[0], reverse=True)
    return [dict(chunk_id=c.chunk_id, source=c.source, metadata=c.metadata,
                 text=c.text, score=float(score), bm25_score=float(score))
            for score, c in ranked_chunks[:limit] if score > 0]


def ranked(args, rag, snapshot, *, stats=None, dense_query=None, original=None):
    from src.pipeline import pipeline as p
    index, version = snapshot
    settings = rag.retrieval
    filters = dict(settings.metadata_filters)
    if rag.qdrant.versioned_ingestion_enabled:
        filters["kb_version"] = version
    for key in ("source", "page"):
        value = getattr(args, key)
        if value is not None:
            # A planner may narrow configured scope but cannot broaden it.
            if key in filters and not p._matches_filter_value(value, filters[key]):
                return [], []
            filters[key] = value
    k = args.top_k
    candidates = max(k, settings.rerank_candidate_k) if args.rerank else k
    if original and p._tokenize(original) == p._tokenize(args.query):
        original = None
    if args.strategy == "lexical":
        subset = p._filter_index_by_metadata(index, filters)
        hits = lexical_hits(args.query, subset, candidates)
    else:
        if original and not dense_query and args.strategy == "semantic":
            dense_query = f"{original}\n{args.query}"
        hits = p.retrieve(args.query, index, k=candidates, use_qdrant=settings.use_qdrant,
                          strategy=args.strategy, rrf_k=settings.rrf_k, collection_name=rag.collection_name(),
                          rag_settings=rag, metadata_filters=filters, dense_query=dense_query)
    if original:
        added = 0
        if args.strategy != "semantic" and index:
            if args.strategy != "lexical":
                subset = p._filter_index_by_metadata(index, filters)
            alternate = lexical_hits(original, subset, candidates, match_compounds=True)
            # Preserve the existing hit metadata on overlap. Only compare ranks across scorers.
            unique = {h["chunk_id"]: h for h in hits}
            before = len(unique)
            for hit in alternate:
                unique.setdefault(hit["chunk_id"], hit)
            added = len(unique) - before
            if not args.rerank:
                scores = p.rrf_fuse([[h["chunk_id"] for h in group] for group in (hits, alternate)],
                                    rrf_k=settings.rrf_k)
                hits = [dict(unique[key], score=scores[key]) for key in sorted(scores, key=scores.get, reverse=True)]
            else:
                hits = list(unique.values())
        audit.event("Query preservation", original=audit.clean(original), planned=audit.clean(args.query),
                    extra_candidates=added, rerank_on_original=args.rerank)
    if args.rerank and args.scheme and args.strategy != "semantic" and index:
        from .shared_chunks import matched_ids
        with audit.measure("Catalogue lookup"):
            ids = matched_ids(args.scheme, version)
        ids.difference_update(h["chunk_id"] for h in hits)
        eligible = p._filter_index_by_metadata([c for c in index if c.chunk_id in ids], filters)
        hints = [dict(chunk_id=c.chunk_id, source=c.source, metadata=c.metadata,
                      text=c.text, score=0., catalogue_hint=True)
                 for c in eligible if safe(c.text)][:min(k, 5)]
        audit.event("Catalogue hints", candidates=len(hints), version=version)
        hits = [*hits, *hints]
    with audit.measure("Passage safety checks"):
        clean_hits = [h for h in hits if all(safe(h[key]) for key in ("text", "source", "chunk_id"))]
    if stats is not None:
        stats["quarantined"] = len(hits) - len(clean_hits)
    hits = clean_hits
    if args.rerank and hits:
        hits = p.rerank_with_cross_encoder(original or args.query, hits, top_k=k, model_name=settings.rerank_model)
    hits = hits[:k]
    return hits, p.filter_evidence(hits, settings.rerank_score_threshold if args.rerank else None)


async def dense_expansion(args, agent):
    """Keep synthetic text out of evidence, history, assessment and synthesis."""
    from src.pipeline import pipeline as p
    from .session import PRIVATE

    if not (args.use_hyde and agent and agent.hyde_available and args.strategy != "lexical"):
        return None, dict(used=False, cost_usd=0., elapsed_ms=0)
    if agent.hyde_draft is not None:
        return agent.hyde_draft

    started = perf_counter()
    rag = agent.settings.rag
    info = dict(model=rag.retrieval.hypothetical_retrieval_model, used=False, cost_usd=None)
    dense = None
    try:
        # Leave time for ordinary retrieval if the optional draft times out.
        with audit.measure("HyDE"):
            draft, cost = await asyncio.wait_for(
                p.draft_hypothetical_query(args.query, rag_settings=rag, system_prompt=agent.limits.hyde_system_prompt),
                timeout=min(10., agent.timeout / 2, agent.remaining() / 2))
        info["cost_usd"] = cost
        if not draft or draft == args.query:
            info["outcome"] = "unchanged"
        elif len(draft) > 2000 or not safe(draft) or PRIVATE.search(draft):
            info["outcome"] = "withheld"
        else:
            dense = draft
            info.update(used=True, outcome="expanded", preview=audit.clean(draft))
    except Exception as exc:
        info.update(outcome="unavailable", error=type(exc).__name__)
    info["elapsed_ms"] = round((perf_counter() - started) * 1000)
    audit.agent_event("HyDE", agent.log_context, strategy=args.strategy, **info)
    agent.hyde_draft = dense, info
    return dense, info


async def search(args, agent=None):
    from src.settings_store import load_settings
    rag = agent.settings.rag if agent else load_settings().rag
    snapshot = agent.snapshot if agent else None
    if snapshot is None or (not snapshot[0] and args.strategy != "semantic"):
        with audit.measure("Index loading"):
            loaded = await asyncio.to_thread(load_index, rag, args.strategy)
        if snapshot is not None and loaded[1] != snapshot[1]:
            raise RuntimeError("Corpus changed during agent turn")
        snapshot = loaded
        if agent:
            agent.snapshot = snapshot
    stats = {}
    dense, hyde = await dense_expansion(args, agent)
    if args.use_hyde and agent and agent.exhausted(hyde["cost_usd"]):
        return Result(text="Budget exhausted after HyDE.", error="budget_exhausted",
                      cost_usd=hyde["cost_usd"], hyde=hyde)
    hits, evidence = await asyncio.to_thread(ranked, args, rag, snapshot, stats=stats, dense_query=dense,
                                              original=getattr(agent, "original_query", None))
    rejected = stats.get("quarantined", 0)
    if rejected:
        audit.event("Passages quarantined", count=rejected)
    guard_evidence(evidence)
    audit.passages(args.query, hits, evidence, args.strategy,
                   "local" if args.strategy=="lexical" or not rag.retrieval.use_qdrant else "Qdrant")
    summary = f"{len(evidence)} passages selected from {len(hits)} results."
    if rejected:
        summary += f" {rejected} unsafe candidates withheld."
    return Result(text=summary, quarantined=rejected, hyde=hyde, cost_usd=hyde["cost_usd"],
                  sources=[h["chunk_id"] for h in evidence], evidence=evidence,
                  retrieved=[h["source"] for h in hits], hits=hits)


def collect(results, budget):
    """Interleave searches by rank so earlier searches cannot use the whole budget."""
    seen, selected = set(), []
    groups = [r.evidence for r in results if r.evidence]
    for row in zip_longest(*groups):
        for hit in row:
            if not hit or hit["chunk_id"] in seen:
                continue
            size = len(hit["chunk_id"]) + len(hit["text"]) + 8
            if size > budget:
                continue
            selected.append(hit)
            seen.add(hit["chunk_id"])
            budget -= size
    return selected


async def synthesize(question, searches, evidence, settings):
    from src.pipeline import pipeline as p
    guard_evidence(evidence)
    gen = settings.rag.generation
    system, prompt = p.build_prompt(
        json.dumps({"question":question, "resolved_searches":searches}, ensure_ascii=False),
        evidence, system=gen.system_prompt, max_context_chars=settings.agent.evidence_chars)
    system += "\n\n" + SYNTHESIS_GUIDANCE
    started = perf_counter()
    cost = 0.
    if settings.use_fake:
        raw = " ".join(f"{p._sentence_summary(h['text'], max_sentences=1)} [{h['chunk_id']}]"
                       for h in evidence[:2])
    else:
        with audit.measure("Answer generation"):
            response = await p._client.chat.completions.create(
                model=gen.model, messages=[{"role":"system","content":system},{"role":"user","content":prompt}],
                **({"temperature":gen.temperature} if gen.temperature is not None else {}))
        raw = (response.choices[0].message.content or "").strip()
        if response.usage and gen.model in p.PRICE_INPUT_PER_1M:
            cost = p._compute_rag_cost(gen.model,response.usage.prompt_tokens,response.usage.completion_tokens)
        else:
            cost = None
    with audit.measure("Citation validation"):
        text = p.normalize_citations(raw,evidence) if settings.rag.normalize_answer_citations else raw
        check = p.validate_citations(text,evidence)
    reason = "answered" if check["valid"] else "citation_rejected"
    if not text or text.lower().rstrip(".")=="i don't know":
        reason = "evidence_insufficient"
    if not safe(text):
        reason = "unsafe_output"
    return dict(content=text if reason=="answered" else p.ABSTENTION, reason=reason,
                sources=check["cited_ids"] if reason=="answered" else [], validation=check,
                cost=cost, elapsed=perf_counter()-started)
