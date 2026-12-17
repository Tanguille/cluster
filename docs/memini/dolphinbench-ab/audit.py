"""Dump a seeded sample of A-vs-B discordant tests for the hand audit."""
import json, random, sys
from pathlib import Path
B = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(B / "dolphinbench"), str(B / "dolphinbench/bench")]
from analyze import JUDGE_TYPES, load, run_dir, specs as release_specs  # one arm-folder mapping for both scripts
from graders.mechanical import load_tool_calls
specs = release_specs()
s = load(B / "results/summary.json")["paired"]["A vs B"]
ids = sorted(s["only_first_ids"] + s["only_second_ids"])
sample = sorted(random.Random(20261215).sample(ids, 30))
for t in sample:
    print(f"\n### {t} ({'A' if t in s['only_first_ids'] else 'B'} passed) {specs[t]['test']}")
    asserts = specs[t]["grade"]["config"]["assertions"]
    for i, a in enumerate(asserts):
        if a["type"] in JUDGE_TYPES:
            print(f"C{i} [{a.get('path')}] {a['criterion']}")
    for arm in "AB":
        g = load(run_dir(arm) / f"grades/morgan/{t}.json")
        calls = load_tool_calls(run_dir(arm) / f"apps/morgan/{t}/calls.jsonl")
        print(f" [{arm}]", " | ".join(f"{c['tool']}{'' if c['result'].get('ok', True) else '!'}" for c in calls if isinstance(c["result"], dict)) or "no calls")
        for c in g["checks"]:
            a = asserts[c["check"]]
            if a["type"] in JUDGE_TYPES:
                m = c.get("messages")
                if m:
                    value = m[1]["content"].split("VALUE (as JSON):\n")[1].split("\n\nCONTEXT:")[0]
                    print(f"  C{c['check']} {'PASS' if c['passed'] else 'FAIL'}: {value}")
                else:
                    print(f"  C{c['check']} {'PASS' if c['passed'] else 'FAIL'} (no judge call)")
            elif not c["passed"]:
                print(f"  mech FAIL C{c['check']} {a['type']} {a.get('tool')} {a.get('path')} {str(a.get('value'))[:120]}")
                for call in calls:
                    if call["tool"] == a.get("tool"):
                        print("     args:", json.dumps(call["args"])[:300])
