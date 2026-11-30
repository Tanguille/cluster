#!/usr/bin/env bash
# Shared by win-test and build-golden: start a Windows VM under QEMU/KVM and talk to it over SSH.
# Callers set `work` (scratch dir holding the private key as ${work}/key) before using these.

readonly WIN_PORT=2222
work=${work:-}
qemu_pid=${qemu_pid:-}

# Stop the VM and drop the scratch directory.
# Globals: work, qemu_pid
win_cleanup() {
    if [[ -n ${qemu_pid} ]]; then kill "${qemu_pid}" 2>/dev/null || true; fi
    if [[ -n ${work} ]]; then rm -rf "${work}"; fi
}

# Run one ssh or scp call against the VM; cmd.exe gets each command line as one string.
# Globals: WIN_PORT, work
# Arguments: $1 ssh|scp, $2 command line (ssh) or local file (scp), $3 Windows path (scp)
to_vm() {
    local tool=$1 arg=$2 dst=${3:-}
    local opts=(-i "${work}/key" -o BatchMode=yes -o StrictHostKeyChecking=no
        -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=3
        -o ServerAliveInterval=3 -o ServerAliveCountMax=2) # a hung guest drops the session in ~6 s
    if [[ ${tool} == scp ]]; then
        scp -P "${WIN_PORT}" "${opts[@]}" -q "${arg}" "Administrator@127.0.0.1:${dst}"
    else
        ssh -p "${WIN_PORT}" "${opts[@]}" Administrator@127.0.0.1 "${arg}"
    fi
}

# Boot an image with -snapshot in the background and wait until sshd answers.
# Globals: WIN_PORT, work, qemu_pid (set), WIN_BOOT_TIMEOUT, WIN_MEMORY_MB
# Arguments: $1 image (opened read-only; guest writes go to an overlay in TMPDIR), $2... extra
#   QEMU arguments
# Outputs: boot time on stdout, QEMU's log on stderr if it dies
# Returns: 1 if QEMU exits or SSH does not answer in time
win_boot() {
    local image=$1 start=${SECONDS} timeout=${WIN_BOOT_TIMEOUT:-180}
    shift
    # restrict=on: the guest reaches nothing; the hostfwd to sshd is the only way in.
    qemu-system-x86_64 -machine q35,accel=kvm \
        -cpu host,hv_relaxed,hv_vapic,hv_spinlocks=0x1fff,hv_time \
        -smp 2 -m "${WIN_MEMORY_MB:-1024}" -display none -vga std \
        -netdev "user,id=n0,restrict=on,hostfwd=tcp:127.0.0.1:${WIN_PORT}-:22" -device e1000,netdev=n0 \
        -drive "file=${image},if=ide,format=qcow2" -snapshot "$@" >"${work}/qemu.log" 2>&1 &
    qemu_pid=$!
    until to_vm ssh 'echo up' 2>/dev/null | grep -q up; do
        if ! kill -0 "${qemu_pid}" 2>/dev/null || ((SECONDS - start > timeout)); then
            echo "win-vm: no SSH within ${timeout} s; QEMU log:" >&2
            cat "${work}/qemu.log" >&2
            return 1
        fi
        sleep 1
    done
    echo "win-vm: up in $((SECONDS - start)) s"
}

# Print an error and stop; callers' EXIT traps clean up.
# Arguments: $@ message
die() {
    echo "${0##*/}: $*" >&2
    exit 1
}

# Stop the VM started by win_boot.
# Globals: qemu_pid (cleared)
win_stop() {
    if [[ -n ${qemu_pid} ]]; then
        kill "${qemu_pid}" 2>/dev/null || true
        wait "${qemu_pid}" 2>/dev/null || true
    fi
    qemu_pid=
}
