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

# Daily block. Runs fire every 5 min and take ~1 min, but this block takes
# longer under concurrencyPolicy Forbid, so a fixed :00 slot gets skipped when
# the previous run overruns; the stamp makes any run in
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

# Weekly recognize window. recognize_backend never unloads models, so scaling
# it to 0 is the only way to free the 2070's VRAM for decision. The window is
# Sunday 01:00-07:00 local; DOW/HM must match gpu-window.yaml's schedules.
# Literal zone: the nextcloud-scripts ConfigMap has Flux substitution disabled.
# Enabled only while decision is scaled down (/health refuses the connection,
# curl rc 7) and before 06:30, so a decision crash on another day never enables
# it. Disabled otherwise, after any running task finishes, so the 07:00
# scale-up of decision finds the VRAM free. Failures here only warn.
DOW=$(TZ=Europe/Brussels date +%u)
HM=$((10#$(TZ=Europe/Brussels date +%H%M)))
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
    # Running = status 2 and updated within 30 min (older ones are stale). A
    # list or parse error counts as running. Wait until 06:45, then force.
    out=$(php occ taskprocessing:task:list --appId=recognize -s 2 --output=json) || out=error
    # shellcheck disable=SC2016  # $ vars belong to php
    running=$(printf '%s' "$out" | php -r '$t = json_decode(stream_get_contents(STDIN), true); if (!is_array($t)) { echo 1; exit; } $n = 0; foreach ($t as $x) { $u = $x["lastUpdated"] ?? null; $u = is_numeric($u) ? (int) $u : strtotime((string) $u); if ($u === false || $u >= time() - 1800) { $n++; } } echo $n;') || running=1
    if [ "$running" != 0 ] && [ "$DOW" -eq 7 ] && [ "$HM" -lt 645 ]; then
        echo "recognize task running, deferring disable" >&2
    else
        timeout 300 php occ app_api:app:disable recognize_backend || echo "WARNING: disabling recognize_backend failed" >&2
    fi
fi

exit "$cron_status"
