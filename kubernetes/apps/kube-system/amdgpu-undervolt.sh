#!/bin/sh
# R9700 power-profile controller, run by the amdgpu-undervolt DaemonSet (env comes from there).
# shellcheck shell=busybox
set -euo pipefail

VM=http://vmsingle-victoria-metrics.observability.svc.cluster.local:8428/api/v1/query
DWELL=900

log() {
    printf '%s %s\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')" "$*"
}

apply_fan_setting() {
    node="$1"
    want="$2"
    node_name=$(basename "$node")

    if [ ! -w "$node" ]; then
        log "skipping $node_name: not writable"
        return
    fi

    echo "$want" >"$node"
    echo c >"$node"
    got=$(tr -d '\000' <"$node" | awk 'NR==2{print $1; exit}')
    if [ "$got" = "$want" ]; then
        log "set $node_name to $want"
    else
        log "$node_name failed: wanted $want, got $got"
    fi
}

find_card() {
    for card in /host-sys/class/drm/card[0-9]/device; do
        [ "$(cat "$card/vendor" 2>/dev/null)" = 0x1002 ] && [ -w "$card/pp_od_clk_voltage" ] || continue
        for hw in "$card"/hwmon/hwmon*; do
            [ -w "$hw/power1_cap" ] && return 0
        done
    done
    return 1
}

# A rejected sysfs write (cap outside the driver's range, commit failing during a GPU reset) is
# logged, not fatal: under set -e it would crashloop the pod, and the next tick retries the cap.
set_cap() {
    echo "$(($1 * 1000000))" >"$hw/power1_cap" || {
        log "write power1_cap=$1W failed"
        return 1
    }
}

# The offset is the same in both profiles, so it is written once at start.
set_offset() {
    { echo "vo $1" >"$card/pp_od_clk_voltage" && echo c >"$card/pp_od_clk_voltage"; } ||
        {
            log "write vo=$1mV failed"
            return 0
        }
    got=$(tr -d '\000' <"$card/pp_od_clk_voltage" | awk '/OD_VDDGFX_OFFSET:/{getline; gsub(/[^0-9-]/,""); print; exit}')
    if [ "$got" = "$1" ]; then
        log "set vo to ${1}mV"
    else
        log "vo failed: wanted ${1}mV, got ${got:-unknown}mV"
    fi
}

# The node can vanish for a moment during a GPU reset: an empty read would fail the arithmetic
# and, under set -e, end the script, so skip the tick and retry on the next one.
read_cap() {
    raw=$(cat "$hw/power1_cap" 2>/dev/null) && [ -n "$raw" ] || {
        log "read power1_cap failed"
        return 1
    }
    cur_w=$((raw / 1000000))
}

# apply_profile NAME REASON: writes the cap only when it differs. Runs every tick, so it also
# undoes anything else that changed the cap.
apply_profile() {
    case $1 in
    balanced) w=$BALANCED_WATTS ;;
    *) w=$EFFICIENCY_WATTS ;;
    esac
    read_cap || return 0
    [ "$cur_w" = "$w" ] && return 0
    set_cap "$w" || return 0
    read_cap || return 0
    if [ "$cur_w" = "$w" ]; then
        log "profile $1: ${w}W ($2)"
    else
        log "profile $1 failed: wanted ${w}W, got ${cur_w}W"
    fi
}

# apply_fan_curve: ACOUSTIC_TARGET_RPM up to FAN_RAMP_START_C, then linear to ACOUSTIC_LIMIT_RPM at
# FAN_RAMP_END_C, on the hotter of junction and memory (the firmware loop only sees junction).
# Speeds up at once and slows down 100 rpm per tick, so it does not hunt audibly.
# An unreadable sensor counts as FAN_RAMP_END_C.
apply_fan_curve() {
    fan_node="$card/gpu_od/fan_ctrl/acoustic_target_rpm_threshold"
    hot=0
    for sensor in temp2_input temp3_input; do
        t=$(cat "$hw/$sensor" 2>/dev/null) || t=
        [ -n "$t" ] || t=$((FAN_RAMP_END_C * 1000))
        t=$((t / 1000))
        [ "$t" -le "$hot" ] || hot=$t
    done
    if [ "$hot" -le "$FAN_RAMP_START_C" ]; then
        rpm=$ACOUSTIC_TARGET_RPM
    elif [ "$hot" -ge "$FAN_RAMP_END_C" ]; then
        rpm=$ACOUSTIC_LIMIT_RPM
    else
        rpm=$((ACOUSTIC_TARGET_RPM + (ACOUSTIC_LIMIT_RPM - ACOUSTIC_TARGET_RPM) * (hot - FAN_RAMP_START_C) / (FAN_RAMP_END_C - FAN_RAMP_START_C)))
        rpm=$((rpm / 100 * 100))
    fi
    # Read back instead of remembered, so a GPU reset that drops the setting is corrected.
    cur=$(tr -d '\000' <"$fan_node" 2>/dev/null | awk 'NR==2{print $1; exit}') || cur=
    [ "$rpm" != "$cur" ] || return 0
    if [ -n "$cur" ] && [ "$rpm" -lt "$((cur - 100))" ]; then
        rpm=$((cur - 100))
    fi
    apply_fan_setting "$fan_node" "$rpm"
}

# Instant query, prints the single value or nothing. PromQL here must not contain + & or %.
q() {
    { wget -qO- -T 10 --post-data "query=$1" "$VM" 2>/dev/null || true; } |
        sed -n 's/.*"value":\[[^,]*,"\([^"]*\)"\].*/\1/p'
}

# True when $1 is a number and $1 $2 $3 holds; missing data is never true.
cmp() {
    [ -n "$1" ] && awk -v a="$1" -v b="$3" "BEGIN{exit !(a $2 b)}"
}

# A malformed value would only fail inside the loop under set -u; refuse it up front instead.
for n in "$EFFICIENCY_WATTS" "$BALANCED_WATTS" "$ACOUSTIC_TARGET_RPM" "$ACOUSTIC_LIMIT_RPM" "$FAN_RAMP_START_C" "$FAN_RAMP_END_C"; do
    if ! echo "$n" | grep -Eq '^[0-9]+$'; then
        log "invalid value '$n': want a whole number, e.g. 210"
        exit 1
    fi
done
if [ "$FAN_RAMP_END_C" -le "$FAN_RAMP_START_C" ]; then
    log "invalid FAN_RAMP_END_C '$FAN_RAMP_END_C': want more than FAN_RAMP_START_C ($FAN_RAMP_START_C)"
    exit 1
fi
if [ "$ACOUSTIC_LIMIT_RPM" -lt "$ACOUSTIC_TARGET_RPM" ]; then
    log "invalid ACOUSTIC_LIMIT_RPM '$ACOUSTIC_LIMIT_RPM': want at least ACOUSTIC_TARGET_RPM ($ACOUSTIC_TARGET_RPM)"
    exit 1
fi
if ! echo "$VOLTAGE_OFFSET_MV" | grep -Eq '^-?[0-9]+$'; then
    log "invalid VOLTAGE_OFFSET_MV '$VOLTAGE_OFFSET_MV': want a whole number, e.g. -100"
    exit 1
fi

until find_card; do
    log "waiting for a writable AMD GPU"
    sleep 5
done
echo manual >"$card/power_dpm_force_performance_level"
apply_fan_setting "$card/gpu_od/fan_ctrl/fan_target_temperature" "$FAN_TARGET_TEMP_C"
apply_fan_setting "$card/gpu_od/fan_ctrl/acoustic_limit_rpm_threshold" "$ACOUSTIC_LIMIT_RPM"
set_offset "$VOLTAGE_OFFSET_MV"
apply_profile efficiency startup
profile=efficiency
changed=$(date +%s)
solar=0
ups_block=1

# Its own loop, so slow queries or a bench hold never delay cooling. "|| true" turns set -e off inside:
# a write rejected during a GPU reset is logged by apply_fan_setting and retried next tick.
while :; do
    apply_fan_curve || true
    sleep 30
done &

# Balanced while 200W solar surplus is exported (5 min to set, 5 min of 100W import to
# clear), 15 min dwell. UPS danger (85% over 5 min, OB/LB/OVER) or missing data forces
# efficiency at once; it lifts after 10 min below 75%, then the dwell applies.
while sleep 30; do
    load5=$(q 'max(max_over_time(network_ups_tools_ups_load[5m]))')
    load10=$(q 'max(max_over_time(network_ups_tools_ups_load[10m]))')
    ups_age=$(q 'time() - max(timestamp(network_ups_tools_ups_load))')
    ups_bad=$(q 'max(network_ups_tools_ups_status{flag=~"OB|LB|OVER"})')
    p1_max=$(q 'max(max_over_time(hass_sensor_power_w{job="homeassistant",entity="sensor.p1_meter_power"}[5m]))')
    p1_min=$(q 'max(min_over_time(hass_sensor_power_w{job="homeassistant",entity="sensor.p1_meter_power"}[5m]))')
    p1_age=$(q 'time() - max(timestamp(hass_sensor_power_w{job="homeassistant",entity="sensor.p1_meter_power"}))')

    force=0
    if ! cmp "$ups_age" '<' 180 || cmp "$load5" '>=' 85 || ! cmp "$ups_bad" '==' 0; then
        force=1
        ups_block=1
    elif [ "$ups_block" = 1 ] && cmp "$load10" '<' 75; then
        ups_block=0
    fi

    if ! cmp "$p1_age" '<' 180; then
        force=1
        solar=0
    elif cmp "$p1_max" '<=' -200; then
        solar=1
    elif cmp "$p1_min" '>=' 100; then
        solar=0
    fi

    # A bench run owns the card while it keeps /tmp/hold fresh (kubectl exec touch), but
    # UPS danger or missing data still forces efficiency through the hold.
    if [ "$force" = 0 ] && [ -n "$(find /tmp/hold -mmin -60 2>/dev/null)" ]; then
        continue
    fi

    want=efficiency
    [ "$solar" = 1 ] && [ "$ups_block" = 0 ] && want=balanced
    now=$(date +%s)
    if [ "$want" != "$profile" ] && { [ "$force" = 1 ] || [ $((now - changed)) -ge "$DWELL" ]; }; then
        profile=$want
        changed=$now
    fi
    apply_profile "$profile" "solar=$solar ups_block=$ups_block force=$force load5=$load5 p1=$p1_min..$p1_max"
done
