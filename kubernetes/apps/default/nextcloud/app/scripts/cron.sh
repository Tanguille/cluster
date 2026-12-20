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

# Recognize on demand: recognize_backend never unloads its models, so the ExApp is on only while photos wait.
# It fits on the 2070 beside decision (docs/nvidia-gpu-control-1.md), so nothing else is touched. Failures only warn.
work=$(php /scripts/recognize-work.php) || work=error
apps=$(php occ app_api:app:list) || work=error
enabled=0
case "$apps" in *recognize_backend*"[enabled]"*) enabled=1 ;; esac
# Not a number: a failed check must not stop an ExApp in the middle of a task.
if [[ ! "$work" =~ ^[0-9]+$ ]]; then
    echo "WARNING: recognize check failed" >&2
elif [ "$work" -gt 0 ]; then
    # Toggle only on a state change: re-enabling may redeploy and drop loaded models.
    if [ "$enabled" -eq 0 ]; then
        timeout 300 php occ app_api:app:enable recognize_backend || echo "WARNING: enabling recognize_backend failed" >&2
    fi
    # These jobs turn queued files into tasks. Nextcloud runs them only from 02:00 to 07:00 UTC unless they are named.
    php -d memory_limit=1536M -f cron.php 'OCA\Recognize\BackgroundJobs\ClassifyImagenetJob' \
        'OCA\Recognize\BackgroundJobs\ClassifyFacesJob' || echo "WARNING: scheduling recognize tasks failed" >&2
elif [ "$enabled" -eq 1 ]; then
    timeout 300 php occ app_api:app:disable recognize_backend || echo "WARNING: disabling recognize_backend failed" >&2
fi

exit "$cron_status"
