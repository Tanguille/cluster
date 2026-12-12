"""Push all Hermes profiles' latest cron outcomes to VictoriaMetrics from one script-only job.

jobs.json is a current-state store. Deleted jobs and outcomes overwritten between polls have no sample.
The latest saved output is read only to spot runs the tool loop guard halted.
"""

import argparse
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

# The tool loop guard's reply (run_agent.py _toolguard_controlled_halt_response) is the whole response, so it
# ends the saved output; a pre-agent provider switch puts its notice above it.
HALT_RE = re.compile(r"## Response\n\n(?:⚠️ Provider fallback: [^\n]*\n\n)?"
                     r"I stopped retrying because I kept running [^\n]* times without making progress\.[^\n]*\n?\Z")


def load_jobs(home):
    stores = [("default", home / "cron/jobs.json")]
    stores += [(path.parents[1].name, path) for path in sorted((home / "profiles").glob("*/cron/jobs.json"))]
    # A broken store must fail the export before the heartbeat can claim it succeeded.
    jobs = []
    for profile, path in stores:
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            continue
        data = json.loads(raw)
        for job in data["jobs"] if isinstance(data, dict) else data:
            if not job.get("last_error") and loop_guard_halted(path.parent / "output" / job["id"],
                                                               timestamp(job.get("last_run_at"))):
                job["last_error"] = "tool loop guard halted the run"
            jobs.append((profile, job))
    return jobs


def loop_guard_halted(output, last_run):
    """Hermes records a run its tool loop guard halted as ok. Drop once NousResearch/hermes-agent#160090 ships."""
    # Hermes saves a run's output before it records the run, so the newest output written by last_run_at is
    # that run's. mtimes, unlike the local filename stamps, stay ordered across a DST change.
    try:
        outputs = [(path.stat().st_mtime, path) for path in output.glob("*.md")]
        latest = max(((mtime, path) for mtime, path in outputs if mtime <= last_run), default=None)
        return bool(latest and HALT_RE.search(latest[1].read_text(errors="replace")))
    except OSError:
        return False


def timestamp(value):
    if not value:
        return 0
    if isinstance(value, (float, int)):
        return value
    return datetime.fromisoformat(value).timestamp()


def escape(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render(jobs, now):
    lines = [f"hermes_cron_jobs_total {len(jobs)}", f"hermes_cron_export_timestamp {now}"]
    for profile, job in jobs:
        labels = {"profile": profile, "id": job["id"], "name": job.get("name") or job["id"]}
        series = ",".join(f'{key}="{escape(value)}"' for key, value in labels.items())
        last_run = timestamp(job.get("last_run_at"))
        next_run = timestamp(job.get("next_run_at"))
        status = job.get("last_status")
        error = job.get("last_error") or ""
        delivery_error = (job.get("last_delivery_error") or "").strip()
        enabled = job.get("enabled", True)
        paused = job.get("state") == "paused" or bool(job.get("paused_at"))

        # -1 is unknown or cancelled. delivery_queued and delivery_failed both follow successful execution.
        execution_ok = -1
        if last_run and status != "cancelled":
            if error or status in ("error", "failed"):
                execution_ok = 0
            elif status in ("ok", "success", "delivery_failed", "delivery_queued"):
                execution_ok = 1

        metrics = {
            "last_run_timestamp": last_run,
            "next_run_timestamp": next_run,
            "last_status_ok": execution_ok,
            "delivery_failed": int(bool(last_run and (status == "delivery_failed" or delivery_error))),
            "enabled": int(enabled),
            "completed": int(job.get("state") == "completed"),
            "paused": int(paused),
            "overdue_seconds": max(0, now - next_run) if next_run and enabled and not paused else 0,
        }
        lines.extend(f"hermes_cron_{metric}{{{series}}} {value}" for metric, value in metrics.items())
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print", action="store_true", help="render the current stores without pushing")
    args = parser.parse_args()
    body = render(load_jobs(Path(os.environ.get("HERMES_HOME", "/opt/data"))), int(time.time()))
    if args.print:
        print(body, end="")
        return
    base = os.environ.get("VM_URL", "http://vmsingle-victoria-metrics.observability.svc.cluster.local:8428")
    request = Request(base.rstrip("/") + "/api/v1/import/prometheus", data=body.encode(),
                      headers={"Content-Type": "text/plain; charset=utf-8"})
    with urlopen(request, timeout=15) as response:
        response.read()


if __name__ == "__main__":
    main()
