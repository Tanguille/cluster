#!/bin/bash
# Called by cron.sh every 5 minutes. recognize_backend never unloads its models and does not fit on the 2070
# beside decision, so this swaps them while photos wait: any amount at night, up to MAX_FILES by day.
# Runbook: docs/nvidia-gpu-control-1.md.
set -euo pipefail

# By day. A session over MAX_FILES still runs on for up to an hour: keep DecisionModelOff's 7h above night plus that.
MAX_FILES=3000 # file checks, two per photo; about 110 a minute
GAP=3600       # seconds between sessions
STALL=1800     # longest task so far: 14 minutes
SETTLE=30      # for a stopped pod to release its VRAM

cd "${NC_ROOT:-/var/www/html}"
STATE="${STATE_DIR:-/var/www/tmp}"
SA="${SA_DIR:-/var/run/secrets/kubernetes.io/serviceaccount}"
session="$STATE/.recognize-session" # present while this script keeps decision down
last="$STATE/.recognize-last"
# Literal zone: the nextcloud-scripts ConfigMap has Flux substitution disabled.
read -r today hm now < <(TZ=Europe/Brussels date '+%F %H%M %s')
hold="$STATE/.recognize-hold-$today" # set after a stall: no new session today
hm=$((10#$hm))
if [ "$hm" -ge 100 ] && [ "$hm" -lt 630 ]; then # night: no limits
    MAX_FILES=1000000000
    GAP=0
fi

warn() { echo "WARNING: recognize: $*" >&2; }

scale_api() {
    curl -fsS -m 10 --cacert "$SA/ca.crt" -H @<(printf 'Authorization: Bearer %s' "$(<"$SA/token")") "$@" \
        "https://$KUBERNETES_SERVICE_HOST:$KUBERNETES_SERVICE_PORT/apis/inference.llmkube.dev/v1alpha1/namespaces/ai/inferenceservices/decision/scale?pretty=false"
}

set_decision() {
    scale_api -o /dev/null -X PATCH -H 'Content-Type: application/merge-patch+json' -d "{\"spec\":{\"replicas\":$1}}"
}

restore_decision() {
    set_decision 1
    touch "$last"
    rm -f "$session"
}

# decision must stay down until recognize is off, so a failed disable is retried on the next run.
# Globals: SETTLE
stop() {
    timeout 300 php occ app_api:app:disable recognize_backend
    sleep "$SETTLE"
    restore_decision
}

# Nextcloud runs these jobs only from 02:00 to 07:00 UTC, unless they are named.
# Globals: queued, tasks
schedule_tasks() {
    if [ "$tasks" -lt 10 ] && [ "$queued" -gt 0 ]; then
        php -d memory_limit=1536M -f cron.php 'OCA\Recognize\BackgroundJobs\ClassifyImagenetJob' \
            'OCA\Recognize\BackgroundJobs\ClassifyFacesJob'
    fi
}

# Globals: session, SETTLE
start() {
    touch "$session"
    set_decision 0
    local rc=0
    for _ in {1..12}; do
        rc=0
        curl -s -m 3 -o /dev/null http://decision.ai.svc.cluster.local:8080/health || rc=$?
        if [ "$rc" -eq 7 ]; then break; fi # refused: no pod behind the Service
        sleep 5
    done
    if [ "$rc" -ne 7 ]; then
        warn "decision did not stop"
        restore_decision
        return
    fi
    sleep "$SETTLE"
    if ! timeout 300 php occ app_api:app:enable recognize_backend; then
        warn "enabling the app failed"
        stop
        return
    fi
    schedule_tasks
}

# Globals: MAX_FILES, GAP, STALL, STATE, session, last, hold, now; sets queued, tasks
main() {
    local work files running ended apps enabled=0 progress scale
    # Both PHP calls below boot Nextcloud, so the file checks come first.
    if [ ! -e "$session" ]; then
        if [ -e "$hold" ]; then return; fi
        if [ -e "$last" ] && [ "$((now - $(stat -c %Y "$last")))" -lt "$GAP" ]; then return; fi
    fi
    work=$(php /scripts/recognize-work.php "$STALL")
    read -r queued tasks running ended <<<"$work"
    files=$((queued + 256 * tasks)) # a task holds up to 256 files
    if [ ! -e "$session" ]; then
        if [ "$files" -eq 0 ] || [ "$files" -gt "$MAX_FILES" ]; then return; fi
    fi
    apps=$(php occ app_api:app:list)
    case "$apps" in *recognize_backend*"[enabled]"*) enabled=1 ;; esac

    if [ ! -e "$session" ]; then
        # Enabled without a session: started by hand, leave it.
        if [ "$enabled" -eq 1 ]; then return; fi
        # Anything but 1 means someone else scaled decision down.
        scale=$(scale_api)
        if [[ "$scale" =~ \"spec\":\{\"replicas\":1\} ]]; then start; fi
        return
    fi

    if [ "$enabled" -eq 0 ]; then
        warn "session without a running app, restoring decision"
        restore_decision
        return
    fi
    progress=$(stat -c %Y "$session")
    if [ "$ended" -gt "$progress" ]; then progress=$ended; fi
    if [ "$((now - progress))" -gt "$STALL" ]; then
        warn "no task finished in $((STALL / 60)) minutes, stopping until tomorrow"
        rm -f "$STATE"/.recognize-hold-*
        touch "$hold"
        stop
    elif [ "$files" -eq 0 ]; then
        if [ "$running" -eq 0 ]; then stop; fi
    # A running session gets twice the room: short tasks count as full ones.
    elif [ ! -e "$hold" ] && [ "$files" -le "$((2 * MAX_FILES))" ]; then
        schedule_tasks
    else
        # Night is over: the running task would otherwise be lost. Not after a stall, where it would hang again.
        stop
        php /scripts/recognize-work.php "$STALL" requeue
    fi
}

main
