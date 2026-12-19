"""Aggregate adjudicated outcomes. Missing labels stay missing."""
from math import ceil


def summarize(rows):
    def rate(key):
        values = [row[key] for row in rows if row.get(key) is not None]
        return sum(values) / len(values) if values else None

    times = sorted(row["elapsed"] for row in rows)
    calls = sum(row["calls"] for row in rows)
    costs = [row.get("cost") for row in rows]
    return {
        "tasks": len(rows),
        "task_success": rate("passed"),
        "grounded": rate("grounded"),
        "hallucination": rate("hallucinated"),
        "retrieval_hit": rate("hit"),
        "cost_usd_per_query": sum(costs) / len(costs) if costs and None not in costs else None,
        "p50_seconds": times[ceil(len(times) * .5)-1] if times else None,
        "p95_seconds": times[ceil(len(times) * .95)-1] if times else None,
        "tool_success": sum(row["ok"] for row in rows) / calls if calls else None,
        "escalation": rate("escalated"),
        "calls": calls,
    }
