"""Local operator console. Run python -m src.agents --help."""
import argparse
import asyncio
import json
import time
import sys

from .agent_loop import Agent
from .memory import Memory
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
    args = parser.parse_args()
    memory, agent = Memory(), Agent()
    while True:
        try:
            question = args.question if args.question is not None else input("Question (/clear or /quit): ")
        except EOFError:
            break
        if question == "/quit":
            break
        if question == "/clear":
            memory.clear()
            if args.question is not None:
                break
            continue
        query = memory.resolve(question)
        start = time.monotonic()
        if args.raw:
            state = await agent.run(query, confirm)
        else:
            state = await run_graph(query, agent, confirm, print)
        if state["status"] == "completed":
            memory.remember(query)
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
