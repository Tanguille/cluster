#!/usr/bin/env bash
# win-test <test.exe> <filter>...: boot a throwaway Windows VM from the golden image, run each
# libtest filter in it, and fail unless every filter ran at least one test and all passed.
set -euo pipefail
# shellcheck source=win-vm.sh
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/win-vm.sh"

# Copy the exe into the VM and run each filter with the workflow's pass rule.
# Globals: work (set), TMPDIR (exported), WIN_GOLDEN
# Arguments: $1 test exe, $2... libtest filters
# Outputs: each filter's test output, ::error:: lines for failures
# Returns: 2 on bad input, 1 if any filter failed or matched no test
main() {
    (($# >= 2)) || {
        echo "usage: win-test <test.exe> <filter>..." >&2
        return 2
    }
    local exe=$1 gen filter out status rc=0
    shift
    # cmd.exe runs the remote command line: only plain libtest paths, nothing it could parse.
    for filter in "$@"; do [[ ${filter} =~ ^[A-Za-z0-9_:]+$ ]] || die "unsupported filter: ${filter}"; done
    [[ -f ${exe} ]] || {
        echo "win-test: no such file: ${exe}" >&2
        return 2
    }
    # Resolve the generation once: the rebuild CronJob may switch `current` during the job, and
    # image and key must come from the same build.
    gen=$(readlink -f "${WIN_GOLDEN:-/golden/current}")
    [[ -f ${gen}/golden.qcow2 && -f ${gen}/id_ed25519 ]] ||
        {
            echo "win-test: no golden image in ${gen}" >&2
            return 2
        }
    echo "win-test: golden $(basename "${gen}")"
    if [[ -z ${TMPDIR:-} && -d /shared ]]; then export TMPDIR=/shared; fi
    work=$(mktemp -d)
    trap win_cleanup EXIT
    # ssh refuses a key others can read, and the mounted copy belongs to the rebuild job.
    install -m 0600 "${gen}/id_ed25519" "${work}/key"
    win_boot "${gen}/golden.qcow2" -rtc base=localtime
    to_vm scp "${exe}" C:/ts.exe
    for filter in "$@"; do
        echo "::group::${filter}"
        status=0
        out=$(to_vm ssh "C:\\ts.exe ${filter} --test-threads=1" 2>&1) || status=$?
        echo "${out}"
        echo "::endgroup::"
        if ((status != 0)) || ! grep -qE '^test result: ok\. [1-9][0-9]* passed;' <<<"${out}"; then
            echo "::error::failed or matched no tests: ${filter} (exit ${status})"
            rc=1
        fi
    done
    return "${rc}"
}

main "$@"
