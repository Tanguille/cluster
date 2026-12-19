#!/bin/bash
set -euo pipefail

cd /var/www/html

if ! php occ status >/dev/null 2>&1; then
    echo "WARNING: Nextcloud not ready, skipping cron job" >&2
    exit 0
fi

# App background jobs (memories, recognize, ...) all run inside cron.php
# Preview generation (Image.php) exhausts the image's 512M PHP limit nightly; the container allows 4Gi.
cron_status=0
php -d memory_limit=1536M -f cron.php || {
    cron_status=$?
    echo "ERROR: cron.php failed" >&2
}

# Daily block. Under concurrencyPolicy Forbid a run that overruns skips the
# next 5-min slot, so a fixed :00 slot can be missed; the stamp makes any run in
# the 02:xx UTC hour pick it up exactly once. If the whole hour was missed
# (rollout, NFS mount hang), the first run after it catches up.
# 10# forces decimal: bash reads "08"/"09" as invalid octal.
HOUR=$((10#$(date -u +%H)))
STAMP="/var/www/tmp/.daily-maintenance-$(date -u +%F)"
if [ "$HOUR" -ge 2 ] && [ ! -e "$STAMP" ]; then
    rm -f /var/www/tmp/.daily-maintenance-*
    touch "$STAMP"
    for c in "app:update --all" files:cleanup "files:scan --all"; do
        # shellcheck disable=SC2086  # word splitting on purpose: "cmd --flag" -> argv
        php occ $c || echo "WARNING: $c failed" >&2
    done
fi

bash /scripts/recognize.sh || echo "WARNING: recognize.sh failed" >&2

exit "$cron_status"
