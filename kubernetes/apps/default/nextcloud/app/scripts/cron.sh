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

# Weekly recognize window, Sunday 01:00-06:30 local (disable deferred to 06:45);
# gpu-window.yaml's 01:00/07:00 schedules bracket it. recognize_backend never unloads models, so disabling the app is
# the only way to free the 2070's VRAM for decision's 07:00 scale-up. Enabled
# only while decision is scaled down (/health refuses the connection, curl rc 7),
# so a decision crash on another day never enables it. Failures here only warn.
# Literal zone: the nextcloud-scripts ConfigMap has Flux substitution disabled.
read -r DOW HM < <(TZ=Europe/Brussels date '+%u %H%M')
HM=$((10#$HM))
rc=0
curl -s -m 3 -o /dev/null http://decision.ai.svc.cluster.local:8080/health || rc=$?
open=0
if [ "$DOW" -eq 7 ] && [ "$HM" -ge 100 ] && [ "$HM" -lt 630 ] && [ "$rc" -eq 7 ]; then
    open=1
fi
state=$(php occ app_api:app:list) || state=error
enabled=0
case "$state" in *recognize_backend*"[enabled]"*) enabled=1 ;; esac
# Toggle only on a state change: re-enabling may redeploy and drop loaded models.
if [ "$open" -eq 1 ] && [ "$enabled" -eq 0 ] && [ "$state" != error ]; then
    timeout 300 php occ app_api:app:enable recognize_backend || echo "WARNING: enabling recognize_backend failed" >&2
elif [ "$open" -eq 0 ] && [ "$enabled" -eq 1 ]; then
    # Any status-2 (running) task, or a list error, defers until 06:45, then force.
    out=$(php occ taskprocessing:task:list --appId=recognize -s 2 --output=json) || out=error
    if [ "$(printf '%s' "$out" | tr -d '[:space:]')" != "[]" ] && [ "$DOW" -eq 7 ] && [ "$HM" -lt 645 ]; then
        echo "recognize task running, deferring disable" >&2
    else
        timeout 300 php occ app_api:app:disable recognize_backend || echo "WARNING: disabling recognize_backend failed" >&2
    fi
fi

exit "$cron_status"
