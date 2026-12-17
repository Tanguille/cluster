#!/usr/bin/env python3
"""Summarise the memini A/B runs: bench/analyze.py [--self-check]. Read-only on runs/, no model calls."""

from __future__ import annotations

import collections
import json
import math
import re
import sqlite3
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT.parent
RUNS = BENCH / "runs"
ARMS = ["A", "B", "A2", "C"]


def pairs_for(b: str) -> list[tuple[str, str]]:
    """Pre-registered comparisons, primary first, against one B variant."""
    return [("A", b), ("C", b), ("A2", "A")]


PAIRS = pairs_for("B")  # B = first test pass
# B's tests ran twice in the same arm folder: the first pass was moved to B-eval1, the rerun is runs/B.
DIRS = {"B": "B-eval1", "B-rerun": "B"}
JUDGE_TYPES = {"field_llm_judge", "recipient_matches", "email_recipients_received"}


def load(path: Path):
    return json.loads(path.read_text())


def passed(grade: dict) -> bool:
    return bool(grade["checks"]) and all(c["passed"] for c in grade["checks"])


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    p, d = k / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return mid - half, mid + half


def mcnemar(x: int, y: int) -> float:
    """Exact two-sided McNemar: binomial(x + y, 0.5) on the discordant pairs."""
    n = x + y
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(x, y) + 1)) / 2 ** n) if n else 1.0


def holm(ps: list[float]) -> list[float]:
    out, running = [0.0] * len(ps), 0.0
    for rank, i in enumerate(sorted(range(len(ps)), key=ps.__getitem__)):
        running = max(running, min(1.0, (len(ps) - rank) * ps[i]))
        out[i] = running
    return out


def compare(results: dict, pairs: list, drop_pairwise: set[str] = frozenset()) -> dict:
    """results: arm -> {test id: bool}; drop_pairwise: "arm/test" keys excluded from any pair using them."""
    rows = []
    for a, b in pairs:
        ids = [t for t in sorted(results[a].keys() & results[b].keys())
               if f"{a}/{t}" not in drop_pairwise and f"{b}/{t}" not in drop_pairwise]
        only_a = [t for t in ids if results[a][t] and not results[b][t]]
        only_b = [t for t in ids if results[b][t] and not results[a][t]]
        rows.append({"pair": f"{a} vs {b}", "n": len(ids),
                     "diff_points": 100 * (len(only_a) - len(only_b)) / len(ids),
                     "only_first": len(only_a), "only_second": len(only_b),
                     "p": mcnemar(len(only_a), len(only_b)), "only_first_ids": only_a, "only_second_ids": only_b})
    for row, adjusted in zip(rows, holm([r["p"] for r in rows])):
        row["p_holm"] = adjusted
    return {r["pair"]: r for r in rows}


def rates(results: dict, drop: set[str] = frozenset()) -> dict:
    out = {}
    for arm, tests in results.items():
        kept = [v for t, v in tests.items() if f"{arm}/{t}" not in drop]
        lo, hi = wilson(sum(kept), len(kept))
        out[arm] = {"passed": sum(kept), "n": len(kept), "rate": sum(kept) / len(kept), "ci95": [lo, hi]}
    return out


def dist(values: list) -> dict:
    v = sorted(values)
    return {"median": statistics.median(v), "p90": v[math.ceil(0.9 * len(v)) - 1]} if v else {}


def morgan() -> dict:
    """Morgan's parsed release (sessions, facts, tests) from the pinned clone."""
    sys.path.insert(0, str(ROOT))
    from harness.submission import read_release
    return read_release(ROOT)["morgan"]


def specs(release: dict | None = None) -> dict:
    """Morgan's tests by zero-padded id."""
    return {str(s["id"]).zfill(3): s for s in (release or morgan())["tests"]}


def memory_use(messages: list) -> tuple[bool, collections.Counter]:
    """Whether a <memory-context> block was injected, and the memory/search tool calls."""
    injected = any(m["role"] == "user" and "<memory-context>" in m["content"] for m in messages)
    tools = collections.Counter(call["name"] for m in messages for call in m.get("tool_calls") or []
                                if call["name"] == "session_search" or call["name"].startswith("memory_"))
    return injected, tools


def run_dir(arm: str) -> Path:
    return RUNS / DIRS.get(arm, arm)


def grade_dir(arm: str) -> Path | None:
    d = run_dir(arm) / "grades/morgan"
    return d if any(d.glob("[0-9]*.json")) else None


def test_metrics(arm: str) -> dict:
    tokens_in, tokens_out, latency, tools, injected, n = [], [], [], collections.Counter(), 0, 0
    for path in sorted((run_dir(arm) / "tests/morgan").glob("*.json")):
        data = load(path)
        messages = data["row"]["messages"]
        if data.get("interrupted") or not messages:
            continue
        n += 1
        hit, calls = memory_use(messages)
        injected += hit
        tools += calls
        usage = [m["usage"] for m in messages if m["role"] == "assistant"]
        tokens_in.append(sum(u["prompt_tokens"] for u in usage))
        tokens_out.append(sum(u["output_tokens"] for u in usage))
        latency.append(sum(a["latency_seconds"] for a in data["attempts"]))
    return {"n": n, "input_tokens": dist(tokens_in), "output_tokens": dist(tokens_out),
            "latency_s": dist(latency), "memory_tool_calls": dict(tools), "memory_context_share": injected / n}


def ingestion_metrics(arm: str) -> dict:
    n = injected = 0
    tools = collections.Counter()
    for path in (RUNS / arm / "ingestion/morgan").glob("*.json"):
        n += 1
        hit, calls = memory_use(load(path)["row"]["messages"])
        injected += hit
        tools += calls
    return {"n": n, "memory_context_share": injected / n, "memory_tool_calls": dict(tools)}


def memini_metrics(arm: str) -> dict | None:
    frozen = RUNS / arm / "memini/frozen/memini.db"
    if not frozen.exists():
        return None
    # immutable: a plain ro open would create -wal/-shm files and break the checkpoint hashes
    db = sqlite3.connect(f"file:{frozen}?mode=ro&immutable=1", uri=True)
    store = {
        "by_tier": {t: [n, chars] for t, n, chars in
                    db.execute("select tier, count(*), sum(length(content)) from memories group by tier")},
        "turn_format": db.execute(
            "select count(*) from memories where json_extract(metadata, '$.format') = 'turn'").fetchone()[0],
        "superseded": db.execute("select count(*) from memories where coalesce(superseded_by, '') <> ''").fetchone()[0],
    }
    kinds = {"rerank_failed": "rerank failed", "rerank_no_match": "rerank matched no candidates",
             "query_embed_failed": "query embed failed", "stored_without_vector": "storing without vector"}
    logs = {}
    for phase in ("ingestion", "tests"):
        counts = dict.fromkeys(kinds, 0)
        for path in (RUNS / arm / "memini/logs").glob(f"{phase}-*.log"):
            for line in path.read_text(errors="replace").splitlines():
                for key, needle in kinds.items():
                    counts[key] += needle in line
        logs[phase] = counts
    return {"store": store, "log_warnings": logs}


def review_metrics(arm: str) -> dict | None:
    files = list((RUNS / arm / "hermes/attempts/review/morgan").glob("*.json"))
    if not files:
        return None
    rows = [load(f) for f in files]
    attempts = [a for r in rows for a in r.get("attempts", [])]
    return {"reviews": len(rows), "status": dict(collections.Counter(r.get("status") for r in rows)),
            "retried": sum(len(r.get("attempts", [])) > 1 for r in rows),
            "memory_remember_calls": sum(a.get("tools_called", []).count("memory_remember") for a in attempts)}


def interventions() -> list[dict]:
    counts = collections.Counter()
    for line in (BENCH / "results/interventions.md").read_text().splitlines():
        if not line.startswith("- "):
            continue
        who, phase = [part.strip() for part in line[2:].split("|")][1:3]
        arm = who.removeprefix("arm ") if who.startswith("arm ") else "shared"
        key = next((label for needle, label in (
            ("repeated identical tool call", "recorder: repeated identical tool call"),
            ("laptop rebooted", "laptop reboot"), ("HTTP 400", "qwen-4 HTTP 400"),
            ("tool list", "harness lost tool list"), ("llama.cpp", "reranker/embedder pods recreated"),
            ("port-forward hung", "reranker port-forward hung")) if needle in line), "other")
        counts[(arm, phase.split()[0], key)] += 1
    return [{"arm": a, "phase": p, "cause": c, "count": n} for (a, p, c), n in sorted(counts.items())]


def regrade(interrupted: set[str]) -> list[dict]:
    """Mechanical checks of interrupted tests from the mock server's call log. Judge checks stay unresolved."""
    tests = specs()
    from graders.mechanical import grade_tool_trace, load_tool_calls
    out = []
    order = ARMS + ["B-rerun"]
    for key in sorted(interrupted, key=lambda k: (order.index(k.split("/")[0]), k)):
        arm, test = key.split("/")
        config = dict(tests[test]["grade"]["config"])
        every = config["assertions"]
        # These evaluators call judge_field_value in the pinned grader; leave them unresolved.
        config["assertions"] = [a for a in every if a["type"] not in JUDGE_TYPES]
        calls = load_tool_calls(run_dir(arm) / "apps/morgan" / test / "calls.jsonl")
        graded = grade_tool_trace(calls, config, test_message=tests[test]["test"])
        ok = all(d["ok"] for d in graded["details"])
        judged = len(every) - len(config["assertions"])
        out.append({"arm": arm, "test": test, "mechanical_passed": ok, "judge_checks_unresolved": judged,
                    "verdict": "fail" if not ok else "unresolved" if judged else "pass"})
    return out


def self_check() -> None:
    # JUDGE_TYPES must match the assertion branches that call the judge in the pinned grader.
    source = (ROOT / "graders/mechanical.py").read_text()
    found = {t for t, body in re.findall(r'atype == "(\w+)":(.*?)(?=\n    (?:el)?if atype ==|\Z)', source, re.S)
             if "judge_field_value(" in body}
    assert found == JUDGE_TYPES, found
    assert abs(mcnemar(8, 1) - 0.0390625) < 1e-9
    assert mcnemar(0, 0) == 1.0 and mcnemar(3, 3) == 1.0
    assert [round(p, 3) for p in holm([0.01, 0.04, 0.03])] == [0.03, 0.06, 0.06]
    lo, hi = wilson(5, 10)
    assert abs(lo - 0.2366) < 1e-3 and abs(hi - 0.7634) < 1e-3
    res = {"A": {"1": True, "2": True, "3": False}, "B": {"1": False, "2": True, "3": True}}
    row = compare(res, [("A", "B")])["A vs B"]
    assert (row["only_first"], row["only_second"], row["n"]) == (1, 1, 3)
    assert compare(res, [("A", "B")], {"B/1"})["A vs B"]["n"] == 2
    assert rates(res, {"A/3"})["A"]["passed"] == 2
    assert not passed({"checks": [{"passed": True}, {"passed": False}]}) and passed({"checks": [{"passed": True}]})
    print("self-check ok")


def main() -> None:
    results, judge_failures, interrupted = {}, {}, set()
    for arm in ARMS + ["B-rerun"]:
        directory = grade_dir(arm)
        if directory is None:
            continue
        grades = {p.stem: load(p) for p in directory.glob("[0-9]*.json")}
        results[arm] = {t: passed(g) for t, g in grades.items()}
        judge_failures[arm] = sorted(t for t, g in grades.items() if "judge_error" in g)
        interrupted |= {f"{arm}/{t}" for t, g in grades.items() if "interrupted" in g}
    checks = regrade(interrupted)
    as_pass = {arm: dict(tests) for arm, tests in results.items()}
    for key in interrupted:
        arm, test = key.split("/")
        as_pass[arm][test] = True
    noise, extra = None, {}
    if "B-rerun" in results:
        flips = compare(results, [("B", "B-rerun")])["B vs B-rerun"]
        arms_rates = rates(results)
        noise = {"first_pass": arms_rates["B"], "rerun": arms_rates["B-rerun"],
                 "diff_points_rerun_minus_first": -flips["diff_points"], "flips": flips["only_first"] + flips["only_second"],
                 "only_first_pass": flips["only_first"], "only_rerun": flips["only_second"], "p": flips["p"],
                 "pooled_400": {"passed": arms_rates["B"]["passed"] + arms_rates["B-rerun"]["passed"],
                                "n": arms_rates["B"]["n"] + arms_rates["B-rerun"]["n"]}}
        results["B-both"] = {k: results["B"][k] and results["B-rerun"][k] for k in results["B"]}
        results["B-either"] = {k: results["B"][k] or results["B-rerun"][k] for k in results["B"]}
        extra = {"sensitivity_B_rerun_as_B": {"paired": compare(results, pairs_for("B-rerun"))},
                 **{f"sensitivity_B_pass_{v}": {"arms": rates({f"B-{v}": results[f"B-{v}"]}),
                                                "paired": compare(results, pairs_for(f"B-{v}"))}
                    for v in ("both", "either")}}
        floor = abs(noise["diff_points_rerun_minus_first"])
        extra["rule_verdict"] = {}
        for name, b in (("first_pass", "B"), ("rerun", "B-rerun")):
            row = next(iter(compare(results, pairs_for(b)).values()))
            extra["rule_verdict"][name] = (
                "memini adds value" if row["p_holm"] < 0.05 and row["diff_points"] > 0 else
                "memini hurts" if row["p_holm"] < 0.05 else
                "no measurable value" if abs(row["diff_points"]) <= floor else "inconclusive")
    summary = {
        "arms": rates({a: results[a] for a in ARMS + ["B-rerun"] if a in results}), "paired": compare(results, PAIRS),
        "noise_floor_B_vs_rerun": noise, **extra,
        # Real arms only: B-both/B-either are derived from B and B-rerun, whose interruptions they inherit.
        "sensitivity_exclude_interrupted": {"arms": rates({a: results[a] for a in ARMS + ["B-rerun"] if a in results},
                                                          interrupted),
                                            "paired": compare(results, PAIRS, interrupted)},
        "sensitivity_interrupted_pass": {"arms": rates(as_pass), "paired": compare(as_pass, PAIRS)},
        "interrupted_regrade": checks, "judge_failures": judge_failures,
        "tests": {arm: test_metrics(arm) for arm in results if (run_dir(arm) / "tests/morgan").is_dir()},
        "ingestion": {arm: ingestion_metrics(arm) for arm in ARMS},
        "memini": {arm: m for arm in ARMS if (m := memini_metrics(arm))},
        "reviews": {arm: m for arm in ARMS if (m := review_metrics(arm))},
        "interventions": interventions(),
    }
    path = BENCH / "results/summary.json"
    path.write_text(json.dumps(summary, indent=2) + "\n")
    print(path)


if __name__ == "__main__":
    self_check() if "--self-check" in sys.argv else main()
