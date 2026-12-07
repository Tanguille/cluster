#!/usr/bin/env bash
# build-golden: install Windows Server 2025 Core (evaluation) unattended into a new generation on
# the golden PVC, boot-test it, then point `current` at it. Skips while the live image is young.
set -euo pipefail
# shellcheck source=win-vm.sh
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/win-vm.sh"

# Absolute, so generation paths compare equal to readlink -f output.
ROOT=$(readlink -f "${GOLDEN_ROOT:-/golden}")
readonly ROOT TEMPLATES=${GOLDEN_TEMPLATES:-/templates}
readonly ISO_URL='https://go.microsoft.com/fwlink/?linkid=2293312'
new_gen= # the generation being built; the EXIT trap deletes it unless it went live

# Install into ${gen}/golden.qcow2 and wait for setup.ps1 to power the VM off.
# Globals: ROOT, TEMPLATES, work
# Arguments: $1 generation directory (gets golden.qcow2 and id_ed25519)
# Outputs: install time on stdout
# Returns: 1 if the install fails or does not finish within GOLDEN_INSTALL_TIMEOUT
install_image() {
    local gen=$1 admin start=${SECONDS}
    ssh-keygen -q -t ed25519 -N '' -C forgejo-windows -f "${gen}/id_ed25519"
    install -m 0600 "${gen}/id_ed25519" "${work}/key"
    # Never stored: the image is reached with the key only.
    admin=$(printf 'Aa1!%s' "$(head -c 18 /dev/urandom | base64 | tr -dc 'A-Za-z0-9')")
    mkdir -p "${work}/cfg"
    sed "s|@ADMIN_PASSWORD@|${admin}|g" "${TEMPLATES}/autounattend.xml" >"${work}/cfg/autounattend.xml"
    sed "s|@SSH_PUBKEY@|$(cat "${gen}/id_ed25519.pub")|g" "${TEMPLATES}/setup.ps1" >"${work}/cfg/setup.ps1"
    xorriso -as mkisofs -quiet -J -r -V CFG -o "${work}/cfg.iso" "${work}/cfg"
    qemu-img create -q -f qcow2 "${gen}/golden.qcow2" 24G
    # Setup needs >= 1,280 MB; network only for online activation. setup.ps1 powers off, so QEMU exiting = done.
    timeout "${GOLDEN_INSTALL_TIMEOUT:-3600}" qemu-system-x86_64 -machine q35,accel=kvm -cpu host \
        -smp 2 -m 2048 -display none -vga std -netdev user,id=n0 -device e1000,netdev=n0 \
        -rtc base=localtime -drive "file=${gen}/golden.qcow2,if=ide,format=qcow2,discard=unmap" \
        -drive "file=${ROOT}/iso/server2025-eval.iso,media=cdrom,readonly=on" \
        -drive "file=${work}/cfg.iso,media=cdrom,readonly=on" -boot once=d >"${work}/install.log" 2>&1 ||
        die "install failed or timed out: $(tail -20 "${work}/install.log")"
    echo "build-golden: installed in $((SECONDS - start)) s"
}

# Boot the new image as a job would, and again 11 days ahead, and check the evaluation licence.
# Globals: work
# Arguments: $1 generation directory
# Outputs: slmgr /dlv licence lines
# Returns: 1 if a boot fails or the licence is not a valid evaluation
check_image() {
    local gen=$1 when out
    for when in localtime "$(date -u -d '+11 days' +%Y-%m-%dT%H:%M:%S)"; do
        win_boot "${gen}/golden.qcow2" -rtc "base=${when}"
        # plain slmgr opens a dialog and hangs over SSH; cscript prints to stdout.
        out=$(to_vm ssh 'cscript //nologo C:\Windows\System32\slmgr.vbs /dlv')
        win_stop
        grep -E 'Description|License Status|Time remaining' <<<"${out}"
        grep -q TIMEBASED_EVAL <<<"${out}" || die "not an evaluation image at ${when}"
        grep -q 'License Status: Licensed' <<<"${out}" || die "licence not valid at ${when}"
    done
}

# Stop the VM, and delete the new generation unless it went live.
# Globals: ROOT, new_gen
on_exit() {
    win_cleanup
    [[ -z ${new_gen} || $(readlink -f "${ROOT}/current" 2>/dev/null) == "${new_gen}" ]] || rm -rf "${new_gen}"
}

# Rebuild when the live image is missing or older than GOLDEN_MAX_AGE_DAYS, then switch to it.
# Globals: ROOT, ISO_URL, work (set), new_gen (set), GOLDEN_MAX_AGE_DAYS, GOLDEN_FORCE
# Outputs: progress on stdout
# Returns: non-zero if any step fails; `current` is then left as it was
main() {
    local old
    exec 9>"${ROOT}/.lock"
    flock -n 9 || die "another build holds ${ROOT}/.lock"
    if [[ -z ${GOLDEN_FORCE:-} && -n $(find "${ROOT}/current/golden.qcow2" -mtime "-${GOLDEN_MAX_AGE_DAYS:-120}" 2>/dev/null) ]]; then
        echo "build-golden: current image is younger than ${GOLDEN_MAX_AGE_DAYS:-120} days, nothing to do"
        return 0
    fi
    # Reuse the cached ISO only if it still matches the digest taken at download.
    if ! (cd "${ROOT}/iso" 2>/dev/null && sha256sum -c --status server2025-eval.iso.sha256); then
        curl -fL --retry 3 --create-dirs -o "${ROOT}/iso/server2025-eval.iso.part" "${ISO_URL}"
        mv "${ROOT}/iso/server2025-eval.iso.part" "${ROOT}/iso/server2025-eval.iso"
        (cd "${ROOT}/iso" && sha256sum server2025-eval.iso >server2025-eval.iso.sha256)
    fi
    new_gen=${ROOT}/gen-$(date -u +%Y%m%d%H%M%S)
    mkdir "${new_gen}"
    work=$(mktemp -d)
    trap on_exit EXIT
    install_image "${new_gen}"
    check_image "${new_gen}"
    old=$(readlink -f "${ROOT}/current" 2>/dev/null || true)
    ln -sfn "$(basename "${new_gen}")" "${ROOT}/current.tmp"
    mv -T "${ROOT}/current.tmp" "${ROOT}/current"
    echo "build-golden: current -> $(basename "${new_gen}")"
    # Keep the previous generation: a job that resolved it before the switch may still be reading it.
    find "${ROOT}" -maxdepth 1 -name 'gen-*' ! -path "${new_gen}" ! -path "${old:-/nonexistent}" -exec rm -rf {} +
}

main "$@"
