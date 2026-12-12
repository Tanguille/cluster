"""Offline Hermes cron exporter fixtures. Set PROMTOOL to also evaluate the shipped alert rules."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "kubernetes/apps/ai/hermes/app"
spec = importlib.util.spec_from_file_location("cron_health", APP / "resources/cron_health_export.py")
cron = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cron)

# Reuse the id across profiles to exercise Prometheus vector matching.
CASES = {
    "execution": {"last_status": "error", "last_error": "failed"},
    "delivery": {"last_status": "delivery_failed", "last_delivery_error": "failed"},
    "both": {"last_status": "error", "last_error": "failed", "last_delivery_error": "failed"},
    "completed": {"enabled": False, "state": "completed", "last_status": "error",
                  "last_error": "failed", "last_delivery_error": "failed"},
    "queued": {"last_status": "delivery_queued"},
    "cancelled": {"last_status": "cancelled"},
    "never": {"last_status": None, "last_run_at": None},
    "paused": {"last_status": "error", "state": "paused"},
    "disabled": {"last_status": "error", "enabled": False},
    "overdue": {"last_status": "ok", "next_run_at": -7200},
}


def jobs(recovered=False):
    return [(profile, {"id": "shared", "name": "scheduled", "last_run_at": 1} |
             ({"last_status": "ok"} if recovered else fields)) for profile, fields in CASES.items()]


class CronHealthTests(unittest.TestCase):
    def test_statuses(self):
        metrics = dict(line.split() for line in cron.render(jobs(), 100).splitlines())
        def gauge(key, profile):
            return float(metrics[f'hermes_cron_{key}{{profile="{profile}",id="shared",name="scheduled"}}'])
        for profile, execution, delivery in (("execution", 0, 0), ("delivery", 1, 1), ("both", 0, 1),
                                              ("queued", 1, 0), ("never", -1, 0), ("cancelled", -1, 0)):
            with self.subTest(profile=profile):
                self.assertEqual((gauge("last_status_ok", profile), gauge("delivery_failed", profile)),
                                 (execution, delivery))
        self.assertEqual(gauge("last_run_timestamp", "never"), 0)
        self.assertEqual(gauge("overdue_seconds", "overdue"), 7300)
        self.assertEqual(gauge("paused", "paused"), 1)
        self.assertEqual(gauge("enabled", "disabled"), 0)
        self.assertEqual(gauge("enabled", "completed"), 0)
        self.assertEqual(gauge("completed", "completed"), 1)

    def test_stores_and_metric_escaping(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            job = {"id": "shared", "name": 'a"b\\c\nd', "last_run_at": "2026-01-01T00:00:00Z"}
            for path, data in ((home / "cron/jobs.json", {"jobs": [job]}),
                               (home / "profiles/team/cron/jobs.json", [job])):
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps(data))
            output = cron.render(cron.load_jobs(home), 100)
            for profile in ("default", "team"):
                self.assertIn('hermes_cron_last_run_timestamp{profile="' + profile +
                              r'",id="shared",name="a\"b\\c\nd"} 1767225600', output)
            (home / "cron/jobs.json").unlink()
            self.assertEqual(cron.load_jobs(home), [("team", job)])
            path.write_text("{")
            with self.assertRaises(json.JSONDecodeError):
                cron.load_jobs(home)

    def test_loop_guard_halt_fails_the_run(self):
        halt = "I stopped retrying because I kept running mcp__toolhive__call_tool 8 times without making progress."
        last_run = 1767225600
        # Each case is the replies of (the run a day earlier, the last run).
        for name, earlier, latest, expected in (
            ("halted", "All good.", "ask\n\n## Response\n\n" + halt, 0),
            ("recovered", halt, "ask\n\n## Response\n\nAll good.", 1),
            ("quoted in the prompt", "All good.", halt + "\n\n## Response\n\nAll good.", 1),
        ):
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "cron/output/job"
                output.mkdir(parents=True)
                (output.parents[1] / "jobs.json").write_text(
                    json.dumps([{"id": "job", "last_run_at": last_run, "next_run_at": last_run + 86400,
                                 "last_status": "ok"}]))
                for day, text in (("2025-12-31", "\n## Response\n\n" + earlier), ("2026-01-01", latest)):
                    file = output / f"{day}_00-00-00.md"
                    file.write_text(text)
                    modified = last_run - (86400 if day < "2026" else 1)
                    os.utime(file, (modified, modified))
                self.assertIn(f'hermes_cron_last_status_ok{{profile="default",id="job",name="job"}} {expected}\n',
                              cron.render(cron.load_jobs(Path(directory)), last_run))

    def test_loop_guard_framed_bodies(self):
        halt = "I stopped retrying because I kept running mcp__toolhive__call_tool 8 times without making progress."
        last_run = 1767225600

        def framed(body, heading=True):
            prompt = "ask"
            return (f"**Prompt Characters:** {len(prompt)}\n## Prompt\n\n{prompt}\n\n"
                    f"**Response Characters:** {len(body)}\n"
                    + ("## Response\n\n" if heading else "") + body + "\n")

        for name, document, expected in (
            ("quoted heading after halt", framed(halt + "\n\n## Response\n\nAll good."), 0),
            ("quoted halt after report", framed("All good.\n\n## Response\n\n" + halt), 1),
            ("halt under a provider fallback notice",
             framed("⚠️ Provider fallback: openai/qwen-4 unavailable; using omniroute/free for this response.\n\n" + halt), 0),
            ("framed without heading", framed(halt, heading=False), 0),
        ):
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "cron/output/job"
                output.mkdir(parents=True)
                (output.parents[1] / "jobs.json").write_text(json.dumps(
                    [{"id": "job", "last_run_at": last_run, "next_run_at": last_run + 3600,
                      "last_status": "ok"}]))
                (output / "2026-01-01_00-00-00.md").write_text(document)
                os.utime(output / "2026-01-01_00-00-00.md", (last_run - 1, last_run - 1))
                self.assertIn(f'hermes_cron_last_status_ok{{profile="default",id="job",name="job"}} {expected}\n',
                              cron.render(cron.load_jobs(Path(directory)), last_run))

    def test_loop_guard_attribution_window(self):
        halt = "I stopped retrying because I kept running mcp__toolhive__call_tool 8 times without making progress."
        last_run = 1767225600
        frequent = {"schedule": {"kind": "interval", "minutes": 2}, "next_run_at": last_run + 120}
        hourly = {"next_run_at": last_run + 3600}
        # Each case is (extra job fields, (filename, saved seconds before last_run, text) files, expected).
        for name, extra, files, expected in (
            ("previous run halt, frequent interval", frequent,
             [("2025-12-31_23-57-00.md", 180, "\n## Response\n\n" + halt),
              ("2025-12-31_23-59-30.md", 30, "\n## Response\n\nAll good.")], 1),
            ("extra fire after a halt, next slot a minute away", {"next_run_at": last_run + 60},
             [("2025-12-31_23-00-00.md", 3600, "\n## Response\n\n" + halt),
              ("2025-12-31_23-59-50.md", 10, "\n## Response\n\nAll good.")], 1),
            # The repeated hour after the DST change: the older halt's local stamp sorts after the newer reply's.
            ("repeated DST hour", hourly,
             [("2025-12-31_23-50-00.md", 1200, "\n## Response\n\n" + halt),
              ("2025-12-31_23-45-00.md", 300, "\n## Response\n\nAll good.")], 1),
            ("halt finished just before the next slot", {"next_run_at": last_run + 5},
             [("2025-12-31_23-59-00.md", 60, "\n## Response\n\nAll good."),
              ("2025-12-31_23-59-50.md", 10, "\n## Response\n\n" + halt)], 0),
            ("current run halt, frequent interval", frequent,
             [("2025-12-31_23-59-30.md", 30, "\n## Response\n\n" + halt)], 0),
            ("halt saved during slow delivery", hourly,
             [("2025-12-31_23-50-00.md", 600, "\n## Response\n\n" + halt)], 0),
            ("in-flight halt after last_run_at", hourly,
             [("2025-12-31_23-59-00.md", 60, "\n## Response\n\nAll good."),
              ("2026-01-01_00-01-00.md", -60, "\n## Response\n\n" + halt)], 1),
        ):
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "cron/output/job"
                output.mkdir(parents=True)
                (output.parents[1] / "jobs.json").write_text(json.dumps(
                    [{"id": "job", "last_run_at": last_run, "last_status": "ok"} | extra]))
                for filename, before, text in files:
                    file = output / filename
                    file.write_text(text)
                    os.utime(file, (last_run - before, last_run - before))
                self.assertIn(f'hermes_cron_last_status_ok{{profile="default",id="job",name="job"}} {expected}\n',
                              cron.render(cron.load_jobs(Path(directory)), last_run))

    def test_loop_guard_unreadable_output(self):
        halt = "I stopped retrying because I kept running mcp__toolhive__call_tool 8 times without making progress."
        last_run = 1767225600
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / "cron").mkdir(parents=True)
            (home / "cron/jobs.json").write_text(json.dumps([
                {"id": "bad", "last_run_at": last_run, "next_run_at": last_run + 3600, "last_status": "ok"},
                {"id": "good", "last_run_at": last_run, "next_run_at": last_run + 3600, "last_status": "ok"},
            ]))
            bad = home / "cron/output/bad"
            bad.mkdir(parents=True)
            os.symlink(home / "cron/output/missing.md", bad / "2026-01-01_00-00-00.md")
            good = home / "cron/output/good"
            good.mkdir(parents=True)
            (good / "2026-01-01_00-00-00.md").write_text("\n## Response\n\n" + halt)
            os.utime(good / "2026-01-01_00-00-00.md", (last_run - 1, last_run - 1))
            rendered = cron.render(cron.load_jobs(home), last_run)
            self.assertIn('hermes_cron_last_status_ok{profile="default",id="bad",name="bad"} 1\n', rendered)
            self.assertIn('hermes_cron_last_status_ok{profile="default",id="good",name="good"} 0\n', rendered)

    @unittest.skipUnless(os.getenv("PROMTOOL"), "set PROMTOOL to run the Prometheus rule fixtures")
    def test_alerts(self):
        series = {}
        for minute in (0, 10, 20, 30):
            for line in cron.render(jobs(recovered=minute == 30), minute * 60).splitlines():
                metric, value = line.split()
                series.setdefault(metric, []).append(value)
        checks = []
        for minute, alert, profiles in (
            (20, "JobFailed", ["execution", "both", "completed"]), (20, "DeliveryFailed", ["delivery", "both", "completed"]),
            (20, "Overdue", ["overdue"]), (30, "JobFailed", []), (30, "DeliveryFailed", []),
            (67, "ExporterStale", [None]), (151, "ExporterStale", []), (151, "ExporterAbsent", [None]),
        ):
            checks.append({"expr": f'sum by(profile) (ALERTS{{alertname="HermesCron{alert}",alertstate="firing"}})',
                           "eval_time": f"{minute}m", "exp_samples": [
                               {"labels": f'{{profile="{profile}"}}' if profile else "{}", "value": 1}
                               for profile in profiles]})
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            rules = subprocess.check_output(["yq", "-o=json", ".spec", str(APP / "prometheusrule.yaml")], cwd=ROOT)
            (tmp / "rules.json").write_bytes(rules)
            fixture = {"rule_files": ["rules.json"], "evaluation_interval": "1m", "tests": [{
                "interval": "10m", "input_series": [{"series": key, "values": " ".join(values)}
                                                     for key, values in series.items()],
                "promql_expr_test": checks}]}
            # Continuous exports preserve the last failed outcome. Its warning still ages out.
            weekly = cron.render([("weekly", {"id": "job", "last_status": "error", "last_run_at": 1,
                                              "enabled": False, "state": "completed",
                                              "last_delivery_error": "failed"})], 0).splitlines()
            fixture["tests"].append({
                "interval": "10m", "input_series": [
                    {"series": key, "values": f"{value}+0x40"} for key, value in (line.split() for line in weekly)],
                "promql_expr_test": [
                    {"expr": f'ALERTS{{alertname="HermesCron{kind}Failed",alertstate="firing"}}',
                     "eval_time": age, "exp_samples": []} for kind, age in (("Job", "61m"), ("Delivery", "361m"))]})
            # The old name's paused sample is still in the lookback when the new name starts firing.
            renamed = []
            for name, state, samples in (("old", "paused", "{value} _ _"), ("new", "scheduled", "_ {value} {value}")):
                job = {"id": "job", "name": name, "state": state, "last_status": "error",
                       "last_run_at": 1, "last_delivery_error": "failed"}
                for line in cron.render([("rename", job)], 0).splitlines():
                    key, value = line.split()
                    if not key.startswith("hermes_cron_export_timestamp"):
                        renamed.append({"series": key, "values": samples.format(value=value)})
            fixture["tests"].append({
                "interval": "10m", "input_series": renamed,
                "promql_expr_test": [
                    {"expr": f'sum by(name) (ALERTS{{alertname="HermesCron{kind}Failed",alertstate="firing"}})',
                     "eval_time": "25m", "exp_samples": [{"labels": '{name="new"}', "value": 1}]}
                    for kind in ("Job", "Delivery")]})
            (tmp / "test.json").write_text(json.dumps(fixture))
            subprocess.run([os.environ["PROMTOOL"], "test", "rules", str(tmp / "test.json")], check=True)


if __name__ == "__main__":
    unittest.main()
