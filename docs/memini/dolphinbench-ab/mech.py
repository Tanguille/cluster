"""Mechanism check: recall the A-fail/B-pass facts from a scratch copy of A's frozen memini. No LLM calls."""
import json, os, shutil, socket, subprocess, sys, time, urllib.request
from pathlib import Path
import yaml
B = Path(__file__).resolve().parents[1]
D = B / "dolphinbench"
sys.path[:0] = [str(D), str(D / "bench")]
from analyze import specs as release_specs
from harness.adapters.hermes_memini import SERVER_ENV, TEST_ENV
from harness.environment import load_environment
env = load_environment(B / "env")
specs = release_specs()
facts = {f["id"]: f for f in yaml.safe_load((D / "registry/personas/morgan/facts.yaml").read_text())["facts"]}
ids = json.loads((B / "results/summary.json").read_text())["paired"]["A vs B"]["only_second_ids"]
work = B / "scratch/mech"
shutil.rmtree(work, ignore_errors=True); work.mkdir()
for f in (B / "runs/A/memini/frozen").iterdir():
    shutil.copy(f, work / f.name)
PORT = 18199
with socket.socket() as s:
    assert s.connect_ex(("127.0.0.1", PORT)) != 0, "port busy"
e = {"HOME": str(work), "PATH": "/usr/bin:/bin", **SERVER_ENV, **TEST_ENV,
     "MEMINI_SQLITE_PATH": str(work / "memini.db"), "MEMINI_HTTP_ADDR": f"127.0.0.1:{PORT}",
     "MEMINI_EMBED_BASE_URL": env["LLM_BASE_URL"], "MEMINI_EMBED_API_KEY": env["LLM_API_KEY"],
     "MEMINI_API_KEY": env["MEMINI_ADMIN_KEY"],
     "MEMINI_CLIENT_DEFAULTS": json.dumps(json.loads((B / "prod-settings.json").read_text()))}
proc = subprocess.Popen([str(B / "bin/memini")], cwd=work, env=e, stdout=(work / "memini.log").open("w"), stderr=subprocess.STDOUT)
def call(path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {env['MEMINI_ADMIN_KEY']}", "Content-Type": "application/json",
                 "X-Memini-Namespace": "morgan", "X-Memini-Home": "cluster"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()
def recall(q):
    r = json.loads(call("/v1/search", {"query": q, "limit": 10, "reinforce": False}))
    assert not r.get("degraded"), r.get("note")
    return [x["memory"] for x in r.get("results") or []]
try:
    for _ in range(150):
        try: call("/readyz"); break
        except OSError: time.sleep(0.2)
    out = {}
    for t in ids:
        spec = specs[t]
        out[t] = {"test": spec["test"], "facts": [facts[i] for i in spec["load_bearing_facts"]],
                  "by_fact": {i: recall(facts[i]["statement"]) for i in spec["load_bearing_facts"]},
                  "by_test": recall(spec["test"])}
    json.dump(out, open(B / "results/mechanism-recall.json", "w"), default=str)
finally:
    proc.terminate(); proc.wait(30)
print("ok", len(out))
