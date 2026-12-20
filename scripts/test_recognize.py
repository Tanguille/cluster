"""recognize.sh swaps two models on one GPU: decision must never come back while recognize still runs."""

import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "kubernetes/apps/default/nextcloud/app/scripts/recognize.sh"
PHP = """#!/bin/bash
case "$*" in
  *recognize-work.php*requeue*) echo requeue >>"$LOG" ;;
  *recognize-work.php*) echo "$WORK" ;;
  *app:list*) echo "recognize_backend (Recognize Backend): 1.1.0 [$APP]" ;;
  *app:enable*) echo enable >>"$LOG"; exit "${ENABLE_RC:-0}" ;;
  *app:disable*) echo disable >>"$LOG"; exit "${DISABLE_RC:-0}" ;;
  *cron.php*) echo schedule >>"$LOG" ;;
esac
"""
CURL = """#!/bin/bash
case "$*" in
  *health*) exit "${HEALTH_RC:-7}" ;;
  *PATCH*) [[ "$*" =~ replicas\\":([0-9]) ]]; echo "decision=${BASH_REMATCH[1]}" >>"$LOG" ;;
  *) echo "{\\"spec\\":{\\"replicas\\":${REPLICAS:-1}},\\"status\\":{}}" ;;
esac
"""
DATE = """#!/bin/bash
echo "2026-12-20 $HM $(/usr/bin/date +%s)"
"""


class RecognizeTests(unittest.TestCase):
    def run_script(self, hm, files, tasks=0, running=0, app="disabled", session=None, last=None, hold=None, ended=0, **env):
        """Return the actions taken and the state files left; session and last are ages in seconds."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state, stubs = root / "state", root / "bin"
            state.mkdir()
            stubs.mkdir()
            (root / "token").write_text("t")
            for name, body in {"php": PHP, "curl": CURL, "date": DATE, "sleep": "#!/bin/bash\n"}.items():
                (stubs / name).write_text(body)
                (stubs / name).chmod(0o755)
            now = int(time.time())
            for name, age in {".recognize-session": session, ".recognize-last": last, ".recognize-hold-2026-12-20": hold}.items():
                if age is not None:
                    (state / name).touch()
                    os.utime(state / name, (now - age, now - age))
            log = root / "log"
            log.touch()
            result = subprocess.run(
                ["bash", str(SCRIPT)],
                env={
                    "PATH": f"{stubs}:/usr/bin:/bin", "LOG": str(log), "HM": hm, "APP": app, "NC_ROOT": tmp, "STATE_DIR": str(state),
                    "SA_DIR": tmp, "KUBERNETES_SERVICE_HOST": "k", "KUBERNETES_SERVICE_PORT": "443",
                    "WORK": f"{files - 256 * tasks} {tasks} {running} {now - ended if ended else 0}", **env,
                },
                capture_output=True, text=True, timeout=30,
            )
            return log.read_text().split(), sorted(p.name.removeprefix(".recognize-") for p in state.iterdir()), result

    def test_start(self):
        for hm, files in (("1400", 500), ("0100", 100000), ("0629", 100000)):
            with self.subTest(hm=hm):
                actions, state, result = self.run_script(hm, files)
                self.assertEqual(actions, ["decision=0", "enable", "schedule"], result.stderr)
                self.assertEqual(state, ["session"])

    def test_does_not_start(self):
        cases = {
            "no work": dict(hm="0200", files=0),
            "backlog by day": dict(hm="1400", files=3001),
            "recent daytime session": dict(hm="1400", files=500, last=600),
            "held after a stall": dict(hm="0200", files=500, hold=600),
            "enabled by hand": dict(hm="0200", files=500, app="enabled"),
            "decision scaled down by someone else": dict(hm="0200", files=500, REPLICAS="0"),
        }
        for name, case in cases.items():
            with self.subTest(name):
                self.assertEqual(self.run_script(**case)[0], [])

    def test_recovers_when_start_fails(self):
        self.assertEqual(self.run_script("0200", 500, HEALTH_RC="0")[:2], (["decision=0", "decision=1"], ["last"]))
        self.assertEqual(self.run_script("0200", 500, ENABLE_RC="1")[:2], (["decision=0", "enable", "disable", "decision=1"], ["last"]))
        self.assertEqual(self.run_script("0200", 500, session=60)[:2], (["decision=1"], ["last"]))

    def test_session(self):
        on = dict(app="enabled", session=600)
        self.assertEqual(self.run_script("0200", 90000, tasks=50, **on)[0], [])
        self.assertEqual(self.run_script("0200", 90000, tasks=3, **on)[0], ["schedule"])
        self.assertEqual(self.run_script("1400", 0, running=1, **on)[0], [])
        self.assertEqual(self.run_script("1400", 0, **on)[:2], (["disable", "decision=1"], ["last"]))
        self.assertEqual(self.run_script("0630", 90000, tasks=50, running=1, **on)[0], ["disable", "decision=1", "requeue"])

    def test_stall_holds_for_the_day(self):
        stalled = dict(tasks=50, running=1, app="enabled", session=7200)
        self.assertEqual(self.run_script("0300", 90000, ended=60, **stalled)[0], [])
        self.assertEqual(self.run_script("0300", 90000, ended=1900, **stalled)[:2], (["disable", "decision=1"], ["hold-2026-12-20", "last"]))

    def test_failed_disable_keeps_decision_down(self):
        actions, state, result = self.run_script("1400", 0, app="enabled", session=600, DISABLE_RC="1")
        self.assertEqual((actions, state), (["disable"], ["session"]))
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
