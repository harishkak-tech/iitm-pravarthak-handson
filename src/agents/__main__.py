"""Local operator console. Run python -m src.agents --help."""
import argparse
import asyncio
import json
import time
import sys

from .agent_loop import Agent
import getpass
from dotenv import load_dotenv
from .session import Session
from .dynamic import propose
from .catalogue import ROOT
from .workflow import run_graph


def confirm(request):
    print(json.dumps(request, ensure_ascii=False))
    try:
        return input("Approve exactly this step? Type yes: ").strip().lower() == "yes"
    except EOFError:
        return False


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", help="Omit for a local interactive session")
    parser.add_argument("--raw", action="store_true", help="Use the Python loop")
    parser.add_argument("--planner", choices=["rules", "model"], default="rules")
    parser.add_argument("--session", help="Resume a named local session")
    parser.add_argument("--no-memory", action="store_true")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    session = None if args.no_memory else Session(getpass.getuser(), args.session)
    agent = Agent(session=session, provider=propose if args.planner == "model" else None)
    if session:
        print("Session:", session.id)
    while True:
        try:
            question = args.question if args.question is not None else input("Question (/clear or /quit): ")
        except EOFError:
            break
        if question == "/quit":
            break
        if question in ("/clear", "/context", "/history"):
            if session is None:
                print("Memory disabled")
            elif question == "/clear":
                session.clear()
            else:
                print(session.read()[0 if question == "/context" else 1])
            if args.question is not None:
                break
            continue
        query = question
        start = time.monotonic()
        if args.raw:
            state = await agent.run(query, confirm)
        else:
            state = await run_graph(query, agent, confirm, print)
        if args.raw:
            print("Planner:", state.get("planner", "blocked"))
        print(state["answer"])
        for item in state["results"]:
            for ref in item.sources:
                print("  Source:", ref)
        print(state["status"], round(time.monotonic() - start, 3), "seconds including review")
        if args.question is not None:
            break


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
