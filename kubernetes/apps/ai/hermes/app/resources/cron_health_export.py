"""Push all Hermes profiles' latest cron outcomes to VictoriaMetrics from one script-only job.

jobs.json is a current-state store. Deleted jobs and outcomes overwritten between polls have no sample.
The latest saved output is read only to spot runs the tool loop guard halted.
"""

import argparse
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

HALT_PREFIX = "I stopped retrying because I kept running "
_PROMPT_FRAME_RE = re.compile(r"(?m)^\*\*Prompt Characters:\*\* (\d+)\n## Prompt\n\n")
_RESPONSE_FRAME_RE = re.compile(r"(?m)^\*\*Response Characters:\*\* (\d+)\n")
_RESPONSE_HEADING = "## Response\n\n"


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
            if not job.get("last_error") and loop_guard_halted(path.parent / "output" / job["id"], job):
                job["last_error"] = "tool loop guard halted the run"
            jobs.append((profile, job))
    return jobs


def wall_clock(value):
    """Hermes-local naive time: ISO values drop their offset, epochs read as UTC."""
    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc).replace(tzinfo=None)
    return datetime.fromisoformat(value).replace(tzinfo=None)


def loop_guard_halted(output, job):
    """Hermes records a run its tool loop guard halted as ok, with this reply as the report.

    Drop once https://github.com/NousResearch/hermes-agent/pull/160090 is in the image.
    """
    last_run = wall_clock(job.get("last_run_at"))
    if not last_run:
        return False
    # Output filenames embed the Hermes-local save time, stamped before delivery and last_run_at.
    # The previous run ended a schedule interval (or one next_run_at spacing) before this one.
    schedule = job.get("schedule") if isinstance(job.get("schedule"), dict) else {}
    minutes = schedule.get("minutes") if schedule.get("kind") == "interval" else None
    if isinstance(minutes, (int, float)) and minutes > 0:
        prev_run = last_run - timedelta(minutes=minutes)
    else:
        next_run = wall_clock(job.get("next_run_at"))
        prev_run = last_run - (next_run - last_run) if next_run and next_run > last_run else None
    latest = None
    try:
        for path in output.glob("*.md"):
            try:
                saved = datetime.strptime(path.stem, "%Y-%m-%d_%H-%M-%S")
            except ValueError:
                continue
            if saved <= last_run and (prev_run is None or saved > prev_run) \
                    and (latest is None or saved > latest[0]):
                latest = (saved, path)
    except OSError:
        return False
    if not latest:
        return False
    try:
        reply = response_body(latest[1].read_text(errors="replace"))
    except OSError:
        return False
    return reply is not None and reply.lstrip().startswith(HALT_PREFIX)


def response_body(text):
    """Framed runs validate the declared length so quoted markers stay body text; legacy runs split on the heading."""
    prompt = _PROMPT_FRAME_RE.search(text)
    if prompt and text.find("## Prompt\n\n") == prompt.end() - len("## Prompt\n\n"):
        frame = _RESPONSE_FRAME_RE.match(text, prompt.end() + int(prompt.group(1)) + 2)
        if not frame:
            return None
        body = text[frame.end():]
        if body.startswith(_RESPONSE_HEADING):
            body = body[len(_RESPONSE_HEADING):]
        count = int(frame.group(1))
        return body[:count] if len(body) in (count, count + 1) else None
    frame = _RESPONSE_FRAME_RE.search(text)
    if frame:
        body = text[frame.end():]
        if body.startswith(_RESPONSE_HEADING):
            body = body[len(_RESPONSE_HEADING):]
        count = int(frame.group(1))
        return body[:count] if len(body) >= count else None
    return text.rpartition("\n## Response\n")[2]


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
