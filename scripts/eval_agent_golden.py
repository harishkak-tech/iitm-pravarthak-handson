"""Explicit live evaluation. Both answer generation and judging can incur API charges."""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.agents.evaluation import compare, DEFAULT

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--golden", type=Path, default=DEFAULT)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--model-planner", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")
    report = asyncio.run(compare(args.golden, args.limit, args.model_planner))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report["summary"], indent=2))
