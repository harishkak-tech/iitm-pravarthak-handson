"""Select unchanged golden questions that failed in every requested run."""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from .results_reader import _connect


@dataclass(frozen=True)
class FailureSubset:
    run_ids: tuple[int, ...]
    entries: list[dict]
    matched: int
    excluded: int

    @property
    def content(self):
        return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in self.entries)

    def preview(self):
        data = f"{self.run_ids}\n{self.content}"
        return dict(count=len(self.entries), matched=self.matched, excluded=self.excluded,
                    fingerprint=hashlib.sha256(data.encode()).hexdigest(),
                    questions=[dict(id=r["id"], question=r["question"]) for r in self.entries])


def recurring_failures(db: Path, golden: Path, run_ids: list[int], limit=None):
    ids = tuple(sorted(set(run_ids)))
    if len(ids) < 2 or len(ids) != len(run_ids):
        raise ValueError("Choose at least two distinct runs.")
    placeholders = ",".join("?" for _ in ids)
    with closing(_connect(db)) as con:
        found = con.execute(
            f"SELECT count(*) FROM golden_runs WHERE id IN ({placeholders})", ids
        ).fetchone()[0]
        if found != len(ids):
            raise ValueError("A selected run no longer exists. Refresh the history.")
        # Missing cases in a limited run must never count as failures.
        rows = con.execute(f"""
            SELECT entry_id, question, json_extract(result_json, '$.expected_behavior') AS expected
            FROM golden_results WHERE run_id IN ({placeholders}) AND pass_fail=0
            GROUP BY entry_id, question, expected HAVING count(DISTINCT run_id)=?
        """, (*ids, len(ids)))
        failures = {tuple(row) for row in rows}
    selected, seen = [], set()
    with golden.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            if row["id"] in seen:
                raise ValueError("Duplicate question IDs in the saved golden set.")
            seen.add(row["id"])
            if (row["id"], row["question"], row["expected_behavior"]) in failures:
                selected.append(row)
    return FailureSubset(ids, selected[:limit], len(selected), len(failures) - len(selected))
