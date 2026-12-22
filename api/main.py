"""api/main.py â€” REFERENCE for Week 3 Lab Step 1.

The completed version. Wraps the local RAG pipeline behind a stable HTTP
contract (Question/Answer with field names question/content) while delegating
to the RAG pipeline internally.

Run with:
    uvicorn api.main:app --reload --port 8000
    # React development server: cd frontend && npm install && npm run dev

Hit with curl:
    curl -X POST http://localhost:8000/ask_batched \
         -H "Content-Type: application/json" \
         -d '{"questions": ["What is RAG?", "Who is eligible for PM-KISAN?"]}'
"""
import asyncio
import json
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, HTTPException
from src import retrieval_trace as audit
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

# RAG pipeline â€” the underlying engine
from src.pipeline.pipeline import RagAnswer as _RagAnswer
from src.pipeline.pipeline import ask_rag as _ask_rag
from src.pipeline.pipeline import close_qdrant_clients


logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger(__name__)


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Public W3 API models â€” locked in ADR 0002
# These are intentionally separate from the W2 internal models (which use
# `text` field names). The endpoint handlers translate between the two.
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
class Question(BaseModel):
    """Public request shape â€” locked in ADR 0002."""
    question: str = Field(min_length=1, max_length=10000)

    @field_validator("question")
    @classmethod
    def reject_blank_question(cls, question: str) -> str:
        if not question.strip():
            raise ValueError("Question must not be blank")
        return question.strip()


class Answer(BaseModel):
    """Public response shape â€” locked in ADR 0002."""
    content: str
    sources: list[str] = Field(default_factory=list)
    cost_usd: float
    retries: int


class BatchQuestions(BaseModel):
    questions: list[str] = Field(min_length=1, max_length=100)
    concurrency: int = Field(default=5, ge=1, le=20)

    @field_validator("questions")
    @classmethod
    def reject_blank_questions(cls, questions: list[str]) -> list[str]:
        if any(not question.strip() for question in questions):
            raise ValueError("Questions must not be blank")
        return questions


class BatchAnswer(Answer):
    question: str


class SingleAnswer(Answer):
    question: str
    retrieved: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    citation_validation: dict[str, Any] = Field(default_factory=dict)
    abstained: bool = False
    reason: str = "answered"
    kb_version: str = ""
    discarded_ids: list[str] = Field(default_factory=list)
    prompt_tokens_by_section: dict[str, Any] = Field(default_factory=dict)


class BatchResponse(BaseModel):
    answers: list[BatchAnswer]


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        close_qdrant_clients()


app = FastAPI(
    lifespan=lifespan,
    title="Capstone API",
    description="Wraps the W2 async pipeline. Contract locked in ADR 0002 (W3); internals upgraded W4+.",
    version="1.0.0",
)


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# /ask_batched â€” non-streaming reference endpoint
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
@app.post("/ask_batched", response_model=BatchResponse)
async def ask_batched(q: BatchQuestions) -> BatchResponse:
    """Answer questions concurrently and return results in request order."""
    log.info("ask_batched  count=%s concurrency=%s", len(q.questions), q.concurrency)
    pipeline_answers = await _ask_rag(q.questions, concurrency=q.concurrency)
    answers = [
        BatchAnswer(
            question=question,
            content=pipeline_ans.content,
            sources=pipeline_ans.sources,
            cost_usd=pipeline_ans.cost_usd,
            retries=pipeline_ans.retries,
        )
        for question, pipeline_ans in zip(q.questions, pipeline_answers)
    ]
    return BatchResponse(answers=answers)


class ChatTurn(BaseModel):
    question: str = Field(max_length=1000)
    answer: str = Field(max_length=1200)


class ChatQuestion(Question):
    history: list[ChatTurn] = Field(default_factory=list, max_length=10)


@app.post("/chat", response_model=SingleAnswer)
async def chat(q: ChatQuestion) -> SingleAnswer:
    return await run_chat(q)


async def run_chat(q, progress=None):
    with audit.capture("Public chat", q.question) as trace:
        audit.event("Input", history_turns=min(5, len(q.history)))
        result = await resolve_chat(q, progress)
        trace["status"] = result.reason
        return result


async def resolve_chat(q, progress=None):
    """Resolve follow-ups against recent dialogue. Only the corpus can supply evidence."""
    from src.agents.answer import agent_answer
    from src.agents.injection_defence import safe
    from src.agents.session import PRIVATE

    if not safe(q.question) or PRIVATE.search(q.question):
        raise HTTPException(400, "Please rephrase without private details or links.")
    history = []
    for turn in q.history[-5:]:
        if safe(turn.question) and not PRIVATE.search(turn.question):
            answer = turn.answer if safe(turn.answer) and not PRIVATE.search(turn.answer) else ""
            history.append([turn.question, answer])
    result = await agent_answer(q.question, history=history, public=True, progress=progress)
    if result.reason in ("blocked","escalated"):
        raise HTTPException(503, result.content)
    return SingleAnswer.model_validate(result.model_dump())


async def chat_events(q):
    """Report progress until the same validated answer as /chat is available."""
    queue = asyncio.Queue()

    def progress(stage, passages=None):
        event = {"type": "status", "stage": stage}
        if passages is not None:
            event["passages"] = passages
        queue.put_nowait(event)

    task = asyncio.create_task(run_chat(q, progress))
    task.add_done_callback(lambda _: queue.put_nowait(None))
    try:
        while (event := await queue.get()) is not None:
            yield json.dumps(event) + "\n"
        answer = task.result()
        yield json.dumps({"type": "final", "answer": answer.model_dump(mode="json")}) + "\n"
    except HTTPException as exc:
        yield json.dumps({"type": "error", "message": exc.detail}) + "\n"
    except Exception:
        log.exception("Chat stream failed")
        yield json.dumps({"type": "error", "message": "Unable to complete the answer. Please try again."}) + "\n"
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@app.post("/chat/stream")
async def stream_chat(q: ChatQuestion):
    return StreamingResponse(chat_events(q), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})


@app.post("/ask_rag", response_model=SingleAnswer)
async def ask_single_rag(q: Question) -> SingleAnswer:
    """Answer one question and include retrieved evidence for inspection."""
    with audit.capture("Policy API", q.question):
        pipeline_ans = await audit.invoke("policy", {"query": q.question}, lambda: _ask_rag(q.question))
    return SingleAnswer(
        question=q.question,
        content=pipeline_ans.content,
        sources=pipeline_ans.sources,
        cost_usd=pipeline_ans.cost_usd,
        retries=pipeline_ans.retries,
        retrieved=pipeline_ans.retrieved,
        evidence=getattr(pipeline_ans, "evidence", []),
        citation_validation=getattr(pipeline_ans, "citation_validation", {}),
        abstained=getattr(pipeline_ans, "abstained", False),
        reason=getattr(pipeline_ans, "reason", "answered"),
        kb_version=getattr(pipeline_ans, "kb_version", ""),
        discarded_ids=getattr(pipeline_ans, "discarded_ids", []),
        prompt_tokens_by_section=getattr(pipeline_ans, "prompt_tokens_by_section", {}),
    )


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# /health â€” liveness probe
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
@app.get("/health")
async def health():
    return {"status": "ok"}


# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# /ask â€” streaming endpoint (the contracted one)
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
async def stream_answer(question_text: str):
    """Async generator yielding the answer word-by-word.

    The RAG pipeline itself is non-streaming; this wrapper streams the
    grounded answer token-by-token to the client.
    """
    pipeline_ans: _RagAnswer = await _ask_rag(question_text)
    streamed_text = pipeline_ans.content
    if pipeline_ans.sources and "[Sources:" not in streamed_text:
        streamed_text = f"{streamed_text}\n\nSources: {', '.join(pipeline_ans.sources)}"
    for word in streamed_text.split(" "):
        yield word + " "
        await asyncio.sleep(0.05)


@app.post("/ask")
async def ask(q: Question):
    """Streaming /ask â€” the contracted endpoint."""
    log.info("ask  question=%r", q.question[:80])
    return StreamingResponse(
        stream_answer(q.question),
        media_type="text/plain",
    )


def _is_streamlit_runtime() -> bool:
    """Return True only when Streamlit is executing this file."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
    except Exception:
        return False

    return get_script_run_ctx() is not None


def run_streamlit_app() -> None:
    """Use the same public/admin UI from either supported Streamlit entrypoint."""
    from api.results_viewer import main

    main()


if _is_streamlit_runtime():
    run_streamlit_app()


# Keep the original API contract, with a same-origin namespace for React.
from api.web_admin import router as admin_router
from api.web_agent import router as agent_router
from fastapi.staticfiles import StaticFiles

app.include_router(admin_router)
app.include_router(admin_router, prefix="/api")
app.include_router(agent_router)
app.include_router(agent_router, prefix="/api")
for route, endpoint, methods in [
    ("/health", health, ["GET"]),
    ("/chat", chat, ["POST"]),
    ("/chat/stream", stream_chat, ["POST"]),
    ("/ask_rag", ask_single_rag, ["POST"]),
    ("/ask_batched", ask_batched, ["POST"]),
    ("/ask", ask, ["POST"]),
]:
    app.add_api_route("/api" + route, endpoint, methods=methods)

# Build with `npm run build` before starting Uvicorn to serve React directly.
frontend_dist = ROOT / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")


