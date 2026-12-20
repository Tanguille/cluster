"""cron.sh turns recognize_backend on while photos wait and off when none do; a failed check changes nothing."""

from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "kubernetes/apps/default/nextcloud/app/scripts/cron.sh"
PHP = """#!/bin/bash
case "$*" in
  *recognize-work.php*) [ "$WORK" = fail ] && exit 1; echo "$WORK" ;;
  *app:list*) echo "recognize_backend (Recognize Backend): 1.1.0 [$APP]" ;;
  *app:enable*) echo enable >>"$LOG" ;;
  *app:disable*) echo disable >>"$LOG" ;;
  *cron.php*Classify*) echo schedule >>"$LOG" ;;
esac
"""


class RecognizeTests(unittest.TestCase):
    def actions(self, work, app):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "php").write_text(PHP)
            (root / "php").chmod(0o755)
            (root / "cron.sh").write_text(SCRIPT.read_text().replace("/var/www/html", tmp).replace("/var/www/tmp", tmp))
            env = {"PATH": f"{tmp}:/usr/bin:/bin", "WORK": work, "APP": app, "LOG": f"{tmp}/log"}
            subprocess.run(["bash", root / "cron.sh"], env=env, check=True, capture_output=True)
            log = root / "log"
            return log.read_text().split() if log.exists() else []

    def test_recognize(self):
        for work, app, want in [
            ("12", "disabled", ["enable", "schedule"]),
            ("12", "enabled", ["schedule"]),
            ("0", "enabled", ["disable"]),
            ("0", "disabled", []),
            ("fail", "enabled", []),
            ("Warning: 12", "enabled", []),
        ]:
            with self.subTest(work=work, app=app):
                self.assertEqual(self.actions(work, app), want)


if __name__ == "__main__":
    unittest.main()
