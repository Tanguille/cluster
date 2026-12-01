# Forgejo Windows Test VM Implementation Plan

**Created:** 2026-11-29
**Status:** In Progress
**Complexity:** High
**Estimated Chunks:** 4 (+1 conditional fallback)
**Branch:** `feat/forgejo-windows-tests`
**Worktree:** `.claude/worktrees/forgejo-windows` (from `origin/main`)

---

## Overview

Give the Forgejo runner a `victory-windows` label that runs Windows-only Rust tests on real Windows without a Windows PC. The job pod cross-compiles on Linux with cargo-xwin, boots a throwaway Windows Server 2025 Core VM (QEMU/KVM, 1 GiB, `-snapshot`) from a golden image, copies the test exe in over SSH, runs it, and discards the VM. A CronJob rebuilds the golden image before the 180-day evaluation licence runs out. If `/dev/kvm` cannot be used from a `hostUsers: false` pod, a Talos `VirtualMachineConfig` on control-1 replaces the in-pod VM (Chunk 5).

Proven on the laptop on 2026-11-29 (`/tmp/opencode/fable/verify.log`): Server 2025 Core at `-m 1024` booted to SSH in 8.1 s (`boot.sh` output) and all 7 VIctory filters passed, including `watch::tests` 39/39, which fails under Wine (Wine does not report `PLACEHOLDER_RESERVATION` from `NtQueryVirtualMemory`).

---

## User Stories

### US-1: Windows tests on a Forgejo PR

**As** the owner **I want** `runs-on: victory-windows` jobs to run Windows test binaries on real Windows **so that** VIctory's Windows-only tests gate PRs.

#### Acceptance Criteria

- [ ] A scratch copy of VIctory with the example workflow passes all 7 filters on the cluster, including `watch::tests` (39 passed).
- [ ] Each job boots its own VM from the golden image with `-snapshot`; nothing is written back to the golden image (its mtime and sha256 are unchanged after a run).
- [ ] The VM has no network beyond the pod-local SSH forward (QEMU `restrict=on`); `Test-NetConnection 1.1.1.1 -Port 443` from inside the VM fails.
- [ ] Boot-to-SSH and total job time on control-1 are recorded.

### US-2: Golden image stays valid

**As** the owner **I want** the golden image rebuilt automatically **so that** the evaluation licence never expires mid-use.

#### Acceptance Criteria

- [ ] A CronJob builds `golden.qcow2` from Microsoft's evaluation ISO unattended, generates a fresh SSH key pair, and swaps the image in atomically (`golden.next.qcow2` → `golden.qcow2` rename after a successful boot test).
- [ ] A failed build leaves the previous image in place.
- [ ] `slmgr /dlv` inside a fresh image reports `TIMEBASED_EVAL` with ≥ 170 days left.

---

## Technical Analysis

### Facts (checked 2026-11-29)

| Fact | Source |
|------|--------|
| `/dev/kvm` exists on control-1, -2, -3 (KVM built in), all AMD-V (SVM) | `talosctl -n <node> ls /dev`, NFD label `feature.node.kubernetes.io/cpu-cpuid.SVM` |
| control-1 is a VM on TrueNAS .27, so its guests are nested | memory, `ptp_kvm` module on control-1 |
| `generic-device-plugin` exposes only `dri` (domain `squat.ai`) | `kubernetes/apps/kube-system/generic-device-plugin/app/helmrelease.yaml` |
| rust podspec: `hostUsers: false`, control-1 required affinity, 2 CPU / 4Gi req, 8Gi limit, 30Gi `shared` emptyDir | `kubernetes/apps/forgejo-runner/forgejo-runner/app/helmrelease.yaml` |
| Repo image pattern: `docker/<name>/Dockerfile` + `.github/workflows/<name>.yaml` (buildx push to `ghcr.io/tanguille/<name>`, path-filtered on `docker/<name>/**`, `packages: write`) | `.github/workflows/timescaledb.yaml`, `vchord.yaml` |
| cargo-xwin image with Rust + Wine: `docker.io/messense/cargo-xwin@sha256:62cdd6e8b73628c7de5c166dd94e044f81ad9fe91026914ffdb9ab14293c4257` (2026-11-26) | `podman image inspect` |
| Test exe needs `+crt-static`: Server Core lacks `VCRUNTIME140.dll` (exit 0xC0000135 / 53 over SSH) | Fable, verified |
| Tests import d3d12/dxgi/d3dcompiler_47/user32 but create no D3D12 device; Server Core has the DLLs | Fable (`llvm-readobj --coff-imports`, `Test-Path`) |
| QEMU host RSS at `-m 1024`: 1.11 GB; guest uses ~0.8 GiB | Fable `measure.sh` |
| Eval: 180 days, rearm count 1; ISO `go.microsoft.com/fwlink/?linkid=2293312` (6.0 GB); unattended install 260 s on the laptop | Fable |
| Talos 1.15 `VirtualMachineConfig` + `StoragePoolConfig`, `talosctl hypervisor start/stop`, macvtap/bridge networking, separate `virtualMachines` memory root | Talos v1.15.0-beta.1 release notes |

Re-check every version and digest from its registry at execution time.

### Design

- **KVM device**: add a `kvm` device to `generic-device-plugin` (`paths: [{path: /dev/kvm}]`, `count: 4`: 3 job slots + the CronJob). Resource name `squat.ai/kvm`. The plugin only runs on nodes labelled `amd.com/gpu: "true"` (control-1), which matches where these pods run. `/dev/kvm` is `crw-rw-rw-` on control-1 and nested KVM is on (`kvm_amd/parameters/nested` = 1), so a `hostUsers: false` pod should open it.
- **Job image** `ghcr.io/tanguille/forgejo-windows-ci`: `FROM messense/cargo-xwin:<version>@sha256:…` (Debian 13 trixie; its rustc is 1.89.0, no `node`, `curl` or `jq`), plus `qemu-system-x86 qemu-utils openssh-client xorriso nodejs jq curl ca-certificates`, Rust **1.100.1** with target `x86_64-pc-windows-msvc` and clippy/rustfmt preinstalled via `rustup` (VIctory's `rust-toolchain.toml`; saves ~1 min per job), and helpers `/usr/local/bin/win-test` and `/usr/local/bin/build-golden`. Trixie's nodejs 20 runs `actions/checkout@v4`; workflows must not use checkout versions that need node24.
- **`win-test <exe> <filter>...`** (bash, `set -euo pipefail`): boot `qemu-system-x86_64 -machine q35,accel=kvm -cpu host,hv_relaxed,hv_vapic,hv_spinlocks=0x1fff,hv_time -smp 2 -m 1024 -display none -vga std -netdev user,id=n0,restrict=on,hostfwd=tcp:127.0.0.1:2222-:22 -device e1000,netdev=n0 -rtc base=localtime -drive file=/golden/current/golden.qcow2,if=ide,format=qcow2 -snapshot` (**no** `readonly=on`: with `-snapshot` QEMU then fails with "Block node is read-only"; the read-only PVC mount protects the base, QEMU opens it read-only and writes an unlinked overlay in `$TMPDIR`), `TMPDIR=/shared`. Resolve the generation once at start, `gen=$(readlink -f /golden/current)`, and use `$gen/golden.qcow2` and `$gen/id_ed25519` for the whole job, so a switch of `current` mid-job cannot pair the old key with the new image. The CronJob deletes a generation only when the next rebuild goes live (weeks later), so `$gen` stays available for the job's lifetime. Wait for SSH with `ssh -p 2222 -i <key> -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=3 Administrator@127.0.0.1 'echo up'` in a loop, 180 s timeout. `scp` the exe to `C:/ts.exe` (forward slash). Run each filter as `C:\ts.exe <filter> --test-threads=1`, apply the workflow's pass rule (`exit 0` and `^test result: ok\. [1-9][0-9]* passed;`), print output, exit non-zero on any failure. A `trap` kills QEMU on exit (nothing to flush with `-snapshot`).
- **Podspec `podspec-windows.yaml`**: copy of `podspec-rust.yaml` (control-1 required, `hostUsers: false`, `automountServiceAccountToken: false`, `homelab-optional`, 4Gi/8Gi, 30Gi `shared`) with image `ghcr.io/tanguille/forgejo-windows-ci:<tag>@sha256:…`, `resources.limits: squat.ai/kvm: 1`, `volumes: [{name: golden, persistentVolumeClaim: {claimName: forgejo-windows-golden, readOnly: true}}]` and on container `main` `volumeMounts: [{name: golden, mountPath: /golden, readOnly: true}]`. The plugin uses the podspec as-is (keeps extra volumes and resources; adds `shared` only if missing). Compile ends before QEMU starts, so the 4Gi request covers the peak (cargo, then ~1.1 GB QEMU).
- **Golden image storage** (`app/windows/`, a subdirectory like `app/cache/`): PVC `forgejo-windows-golden`, ceph-block RWO 50Gi, `prune: disabled`. Layout: `iso/`, `gen-<timestamp>/{golden.qcow2,id_ed25519}`, and a symlink `current` → the live generation, switched atomically (`ln -sfn gen-X current.tmp && mv -T current.tmp current`), so image and key always change together. Old generations are deleted after a new one goes live, keeping one previous. Jobs and the CronJob all run on control-1, so RWO is enough (one node, many readers). No kopiur backup: the CronJob rebuilds it.
- **Rebuild CronJob** `forgejo-windows-golden` in `app/windows/`: schedule every 150 days is not expressible in cron, so run **weekly** (`0 3 * * 0`) and rebuild only when `current/golden.qcow2` is older than 120 days or missing (check the mtime first; exit 0 otherwise). Also allow a manual run (`kubectl create job --from=cronjob/…`); `build-golden` holds `flock /golden/.lock` because a manual Job ignores `concurrencyPolicy`. Steps: download the ISO to the PVC (`iso/server2025-eval.iso`; reuse it if its sha256 matches the stored one), generate a random Administrator password (never stored) and an `ed25519` key pair, render `autounattend.xml` + `setup.ps1` (from a ConfigMap) into a small config ISO (`genisoimage`/`xorriso` in the job image), run the unattended install into `gen-<ts>/golden.qcow2` (24G, `-m 2048`: setup needs ≥ 1,280 MB; no compression: the proven image is the uncompressed one), then boot that same file with `-snapshot` and `restrict=on` and check SSH + `cscript //nologo C:\Windows\System32\slmgr.vbs /dlv` (plain `slmgr` opens a dialog and hangs over SSH), and again with `-rtc base=<now+11 days>` to check the evaluation does not demand online activation. Only then switch `current` to the new generation. Runs on control-1 with `squat.ai/kvm: 1`, the same image, `concurrencyPolicy: Forbid`. A PrometheusRule alerts when the last successful run is older than 30 days (`kube_cronjob_status_last_successful_time`), since an image only goes stale if runs keep failing.
- **Network**: job VMs use slirp inside the pod, so `forgejo-runner-jobs` CNP needs no change. The CronJob pod needs internet 443 to download the ISO; it is not selected by the job CNP (no `managed-by: forgejo-runner` label), and the namespace deny overlays allow internet. Add a CNP for the CronJob pod: ingress denied, egress only DNS and `world` 80/443 (same pattern as `forgejo-runner-jobs`). Verify in Chunk 3 that OpenSSH Server is inbox on Server 2025 so `setup.ps1` needs no network.
- **No secrets in git**: the key pair and password are generated per build; the repo holds only templates. The `setup.ps1` template contains a key placeholder, not a key, and deletes `C:\Windows\Panther\unattend.xml` (plaintext password) before power-off.
- **Who can use it**: the runner is instance-scoped and registration is disabled, so only the owner's repos exist; any of them with Actions on can use `victory-windows` (KVM + golden image). Documented, accepted.

### New Files

| File | Purpose |
|------|---------|
| `docker/forgejo-windows-ci/Dockerfile` | Job image |
| `docker/forgejo-windows-ci/win-test.sh` | Boot VM, copy exe, run filters |
| `docker/forgejo-windows-ci/build-golden.sh` | CronJob entrypoint |
| `.github/workflows/forgejo-windows-ci.yaml` | Build and push the image (pattern: `vchord.yaml`) |
| `kubernetes/apps/forgejo-runner/forgejo-runner/app/windows/kustomization.yaml` | Includes the below + `configMapGenerator` for the templates |
| `kubernetes/apps/forgejo-runner/forgejo-runner/app/windows/pvc.yaml` | Golden image PVC |
| `kubernetes/apps/forgejo-runner/forgejo-runner/app/windows/cronjob.yaml` | Rebuild CronJob |
| `kubernetes/apps/forgejo-runner/forgejo-runner/app/windows/networkpolicy.yaml` | CronJob ingress deny |
| `kubernetes/apps/forgejo-runner/forgejo-runner/app/windows/autounattend.xml` | Server 2025 Core unattend template (from Fable, password as placeholder) |
| `kubernetes/apps/forgejo-runner/forgejo-runner/app/windows/setup.ps1` | First logon: sshd, key, firewall rule, power off |

### Modified Files

| File | Changes |
|------|---------|
| `kubernetes/apps/kube-system/generic-device-plugin/app/helmrelease.yaml` | Add `kvm` device |
| `kubernetes/apps/forgejo-runner/forgejo-runner/app/kustomization.yaml` | Add `./windows` |
| `kubernetes/apps/forgejo-runner/forgejo-runner/app/helmrelease.yaml` | `victory-windows` label + `podspec-windows.yaml` |
| `docs/forgejo.md` | Windows section: label, how it works, example workflow, golden rebuild, licence |
| `.renovaterc.json5` | Only if the image workflow's base digest is not picked up by the existing Dockerfile manager (check) |

### Conventions Checklist

- [ ] `.yaml` only, block style, schema comment on every manifest, no version-pin comments, images `tag@sha256`
- [ ] Shell scripts `set -euo pipefail`, pass `shuck check` (`validate-pr.sh`)
- [ ] Repo is public: no hostnames, keys, passwords or serials in templates
- [ ] Ask before push, PR, `flux reconcile`, `talosctl apply`, or running the CronJob
- [ ] Conventional commits, no Claude attribution

---

## Decisions & Trade-offs

1. **Per-job VM in the pod vs always-on VM.** Per job: clean state every run, zero idle cost, no LAN exposure. Chosen (owner, 2026-11-29).
2. **Talos `VirtualMachineConfig`** is the fallback only (Chunk 5): native and unprivileged, but long-lived, no per-run reset in the 1.15 notes, reached over LAN, node-level rollout.
3. **Evaluation licence + rebuild CronJob** (owner, 2026-11-29). No key in the repo.
4. **Own image** in `docker/` → ghcr (owner, 2026-11-29), like timescaledb/vchord. Tag = base cargo-xwin version (e.g. `0.24.2`), rebuilt in place; Renovate tracks the digest (repo pattern: tag from the Dockerfile `ARG`).
5. **Weekly CronJob with a 120-day age check** instead of a 150-day schedule (cron cannot express it). Leaves ~8 retries before the 180-day expiry, plus a stale-run alert.
6. **Raw `batch/v1` CronJob**, like `seerr/cleanup.yaml` (app-template `type: cronjob` adds nothing for one container).

---

## Dependencies

- Chunk 1's KVM check decides between Chunks 3-4 (pod QEMU) and Chunk 5 (Talos VM).
- External: `messense/cargo-xwin` base image, Microsoft evaluation ISO link, Debian `qemu-system-x86`/`openssh-client`/`xorriso` packages.

---

## Execution Plan

### Progress Tracker

#### Wave 1 (parallel) — Foundations

- [x] Chunk 1: KVM device + userns check on control-1
- [x] Chunk 2: Job image + `win-test` + build workflow (#7469, image `ghcr.io/tanguille/forgejo-windows-ci:0.24.2@sha256:e6c057b4…`)

#### Wave 2 (sequential) — Golden image

- [x] Chunk 3: Golden PVC, templates, rebuild CronJob, first build (#7474, fixes #7487/#7488)

#### Wave 3 (sequential) — Runner label and docs

- [ ] Chunk 4: `victory-windows` label + podspec, E2E, docs (depends on 3)

#### Conditional — only if Chunk 1's check fails

- [ ] Chunk 5: Talos `VirtualMachineConfig` fallback (replaces Chunks 3-4; builds its own disk)

### Wave Conflict Matrix

| Chunk | Write Set | Dependencies | Wave |
|-------|-----------|--------------|------|
| 1 | `kubernetes/apps/kube-system/generic-device-plugin/app/helmrelease.yaml` | None | 1 |
| 2 | `docker/forgejo-windows-ci/**`, `.github/workflows/forgejo-windows-ci.yaml`, (`.renovaterc.json5` if needed) | None | 1 |
| 3 | `kubernetes/apps/forgejo-runner/forgejo-runner/app/windows/**`, `kubernetes/apps/forgejo-runner/forgejo-runner/app/kustomization.yaml` | 1, 2 | 2 |
| 4 | `kubernetes/apps/forgejo-runner/forgejo-runner/app/helmrelease.yaml`, `docs/forgejo.md` | 3 | 3 |
| 5 | `talos/nodes/controlplane/control-1.yaml.j2` (or a new patch beside it), `kubernetes/apps/forgejo-runner/forgejo-runner/app/{networkpolicy,helmrelease,secret.sops}.yaml`, `docker/forgejo-windows-ci/win-test.sh`, `docs/forgejo.md` | 1 failed (replaces 3-4) | conditional |

---

### Chunk 1: KVM device and userns check

**Status:** Complete · **Wave:** 1 · **Estimated Context:** ~15k · **Complexity:** Low

#### Scope

- `kubernetes/apps/kube-system/generic-device-plugin/app/helmrelease.yaml`: add a second `--device` block:

  ```yaml
  - --device
  - |
    name: kvm
    groups:
      # forgejo-runner Windows jobs (capacity 3) + the golden rebuild CronJob
      - count: 4
        paths:
          - path: /dev/kvm
  ```

#### Detailed Steps

1. Verify branch/worktree; `git fetch && git rebase origin/main`.
2. Make the edit; `validate-pr.sh`. Commit `feat(generic-device-plugin): expose /dev/kvm`.
3. Ask the owner to push/merge (can ship alone; harmless). After Flux applies, confirm `kubectl get node control-1 -o jsonpath='{.status.allocatable.squat\.ai/kvm}'` = `4` (the plugin runs only on control-1).
4. **Userns check** (ask before applying; delete afterwards): a Pod in `forgejo-runner` with `hostUsers: false`, `nodeSelector: kubernetes.io/hostname: control-1`, `resources.limits.squat.ai/kvm: 1`, image `docker.io/library/python:3-slim@sha256:<registry digest>`, command `python3 -c "import fcntl,os; fd=os.open('/dev/kvm', os.O_RDWR); print('KVM_GET_API_VERSION', fcntl.ioctl(fd, 0xAE00))"`. Expect `12`.
5. Record the result in this plan. **If it fails** (EACCES/EPERM), stop: report to the owner and continue with Chunk 5 instead of 3-4 (owner decision on 2026-11-29: Talos VM fallback, not `hostUsers: true`).

#### Verification

- [ ] Allocatable `squat.ai/kvm` = 4 on control-1.
- [ ] Probe prints `KVM_GET_API_VERSION 12` from a `hostUsers: false` pod.

**Result (2026-11-30):** #7465 merged; control-1 allocatable `squat.ai/kvm: 4` (`dri` still 5). Probe pod (`hostUsers: false`, all capabilities dropped, RuntimeDefault seccomp, `python:3-slim@sha256:08a4c22c…`): uid_map `0 3698982912 65536`, `KVM_GET_API_VERSION 12`, `KVM_CREATE_VM` returned an fd. Chunk 5 not needed.

---

### Chunk 2: Job image

**Status:** Complete (pending merge) · **Wave:** 1 · **Estimated Context:** ~35k · **Complexity:** Medium

#### Scope

`docker/forgejo-windows-ci/{Dockerfile,win-test.sh,build-golden.sh}`, `.github/workflows/forgejo-windows-ci.yaml`.

#### Detailed Steps

1. `Dockerfile`: `ARG CARGO_XWIN_VERSION=<version>` and `FROM docker.io/messense/cargo-xwin:${CARGO_XWIN_VERSION}@sha256:<digest>`; `apt-get install --no-install-recommends qemu-system-x86 qemu-utils openssh-client xorriso nodejs jq curl ca-certificates`; `rustup toolchain install 1.100.1 --profile minimal -c clippy,rustfmt -t x86_64-pc-windows-msvc`; `COPY win-test.sh /usr/local/bin/win-test`, `COPY build-golden.sh /usr/local/bin/build-golden`.
2. `win-test.sh` per the Design section. Pass rule identical to VIctory's workflow. `trap` shuts the VM down (`kill` the QEMU pid) on exit. Prints boot-to-SSH seconds.
3. `build-golden.sh` per the Design section (Chunk 3 provides the templates at `/templates`). Port Fable's `vm.sh install` (`/tmp/opencode/fable/scripts/vm.sh`) and the config-ISO creation. Age check first. Store the ISO sha256 next to it.
4. Workflow: copy `.github/workflows/vchord.yaml`, path filter `docker/forgejo-windows-ci/**`, `timeout-minutes: 45` (5 GB base), tag `ghcr.io/tanguille/forgejo-windows-ci:${CARGO_XWIN_VERSION}` read from the Dockerfile `ARG` like `vchord.yaml` does. Confirm a Renovate manager matches `image:` lines inside the runner's `podSpecs` strings (the bjw-s job image there shows whether one does); add a regex manager if not. Check Renovate picks up the Dockerfile `FROM` (existing `dockerfile` manager); add a rule only if not.
5. Local test with the **exact final** QEMU command line (hv_*, `restrict=on`, no `readonly`): `podman build`, then run `win-test` against Fable's golden image (laid out as `/golden/current/{golden.qcow2,id_ed25519}`, mounted read-only) and the VIctory static test exe, with `--device /dev/kvm`. Expect 7/7 PASS.
6. Commit; **ask the owner** to merge so the image workflow runs on main (`workflow_dispatch` needs the workflow on the default branch). Record the pushed digest.

#### Verification

- [ ] `docker-lint` (hadolint) and `shuck` pass via `validate-pr.sh`.
- [ ] Local `win-test` run: 7/7 PASS, VM process gone afterwards.

**Result (2026-11-30):** image builds (Rust 1.100.1 + msvc target, cargo-xwin 0.24.2, node 20, QEMU 10.0.13, MSVC SDK cached in `/opt/xwin`, 7.3 GB). Local run in the image with `--device /dev/kvm` and Fable's golden image mounted read-only: build 52 s, VM up in 9 s, all 7 filters passed (`watch::tests` 39/39), golden sha256 unchanged, no QEMU left. A filter matching no test fails the run (exit 1). Shared VM code lives in `win-vm.sh` (sourced; shuck per-file ignores S085/C003). Renovate already bumps images inside `podSpecs` strings (#7460), so no manager was added.

---

### Chunk 3: Golden image PVC and rebuild CronJob

**Status:** Complete · **Wave:** 2 · **Estimated Context:** ~45k · **Complexity:** High

#### Prerequisites

Chunk 1 check passed; Chunk 2 merged to main and its image pushed (digest known).

#### Detailed Steps

1. `app/windows/` files per New Files. `autounattend.xml` and `setup.ps1` from `~/.cache/fable-win/vm/cfg/`, with the password and the SSH public key replaced by placeholders `@ADMIN_PASSWORD@` / `@SSH_PUBKEY@` that `build-golden` fills. Remove Fable's laptop key and hostname comment. Rename the firewall rule from `fable-sshd` to `sshd`.
2. `configMapGenerator` `forgejo-windows-templates` from the two files (`disableNameSuffixHash: true`, `kustomize.toolkit.fluxcd.io/substitute: disabled` annotation: the XML/PS1 contain `$`).
3. CronJob (raw `batch/v1`): `schedule: "0 3 * * 0"`, `concurrencyPolicy: Forbid`, `hostUsers: false`, control-1 required affinity, `squat.ai/kvm: 1`, requests 2 CPU / 3Gi, limit 4Gi, `priorityClassName: homelab-optional`, `activeDeadlineSeconds: 7200`, mounts PVC rw at `/golden` and templates at `/templates`, emptyDir for scratch.
4. Add `./windows` to `app/kustomization.yaml`.
5. After merge (ask): run once with `kubectl -n forgejo-runner create job --from=cronjob/forgejo-windows-golden golden-initial`. Record install time on control-1 (nested) and the image size.

#### Verification

- [ ] `current` → `gen-<ts>/` with `golden.qcow2` and `id_ed25519`; the job log shows `TIMEBASED_EVAL` with days left, and the +11-day boot still reports the evaluation as valid.
- [ ] Second manual run exits early (age check) without touching the image.

**Result (2026-12-01):** the first build (`golden-initial`) installed but never answered SSH. Reproduced locally: the inbox `OpenSSH-Server-In-TCP` rule does not cover the Public profile QEMU's user network gets (the `-Profile Any` rule had been dropped in #7474's simplify), and an offline install leaves the evaluation in a 10-day grace period. #7487 restored the rule, gives the install VM network and runs `slmgr /ato`; #7488 bumped the digest. `golden-2`: install 661 s on control-1, check boots SSH in 12-13 s, `TIMEBASED_EVAL` Licensed now and at +11 days, `current -> gen-20261201000805`.

**Deviations (2026-11-30):** the CronJob is an app-template `type: cronjob` HelmRelease (the repo pattern, `seerr/cleanup.yaml`), not a raw `batch/v1` one. No new PrometheusRule: the Job keeps no `ttlSecondsAfterFinished`, so a failed rebuild holds `KubeJobFailed` until handled, which covers a stale image.

---

### Chunk 4: Runner label, E2E, docs

**Status:** Not Started · **Wave:** 3 · **Estimated Context:** ~40k · **Complexity:** Medium

#### Detailed Steps

1. In the runner HelmRelease: add `victory-windows:k8s:///config/podspec-windows.yaml` to `runner.labels`, and `podspec-windows.yaml` per Design (a comment says why `squat.ai/kvm` and the read-only golden mount).
2. Example workflow in `docs/forgejo.md` (new "Windows tests" subsection): `runs-on: victory-windows`, steps `actions/checkout@v4`, then `exe=$(RUSTFLAGS="-C target-feature=+crt-static" cargo xwin test --target x86_64-pc-windows-msvc --locked --all-features --lib -p victory-gpu --no-run --message-format=json | jq -r 'select(.profile.test == true) | .executable // empty')`, then `win-test "$exe" <filters…>`. fmt/clippy run as `cargo fmt --check` / `cargo xwin clippy --target x86_64-pc-windows-msvc` in the same job. Document the licence, the rebuild CronJob, how to force a rebuild, and that VIctory's workflow change is the owner's to apply.
3. After merge (ask): create a private scratch repo with a copy of VIctory's PR branch plus the example workflow, enable Actions, push, and check US-1. Record boot-to-SSH and job time on control-1. Delete the scratch repo afterwards.

#### Verification

- [ ] US-1 criteria checked with log excerpts (from `/var/lib/gitea/actions_log/...` as before).
- [ ] Golden image sha256 unchanged after the run.
- [ ] Peak memory of the job pod recorded from VictoriaMetrics (build peak vs QEMU).

---

### Chunk 5 (conditional): Talos VM fallback

**Status:** Not Started · Only if Chunk 1 step 4 fails.

#### Outline (detail it when triggered; re-read the Talos 1.15 docs, not just release notes)

1. `StoragePoolConfig` + `VirtualMachineConfig` on control-1 (patch beside `talos/nodes/controlplane/control-1.yaml.j2`): Server 2025 Core, 2 vCPU, 1 GiB, installed by the Talos VM itself from the evaluation ISO via the content library (Chunk 3's CronJob cannot exist here: it needs KVM in a userns pod, which is what failed), `powerState: running`, bridge or macvtap on the LAN with a fixed address.
2. `win-test` gains a remote mode: SSH to that address instead of booting QEMU. Each job copies its exe to its own directory, `C:/jobs/<GITHUB_RUN_ID>-<GITHUB_JOB>/ts.exe`, and deletes it afterwards. Remote jobs are serialized: the documented workflow uses a constant `concurrency: group: victory-windows-vm` (no cancel-in-progress), because the tests touch machine-wide memory state and must not overlap on one VM. The VM is reset by re-provisioning its disk on a schedule (no per-run snapshot available), so state can leak between runs: document it.
3. Job CNP: allow egress from `victory-windows` job pods to the VM address on 22 only.
4. Runner wiring (replaces Chunk 4): add `victory-windows:k8s:///config/podspec-windows.yaml` to the runner labels with a podspec that has **no** KVM device and no golden mount (copy of `podspec-rust.yaml` with the job image, the VM address and the SSH key from a SOPS secret mounted read-only). Document the label, the serialization and the reset schedule in `docs/forgejo.md`, then run the Chunk 4 E2E against the remote VM.
5. Ask before `just talos apply-node control-1`.

---

## Testing Strategy

### Unit Tests

None; shell scripts get `shuck` and a local end-to-end run (Chunk 2 step 5).

### E2E Verification

- [ ] Chunk 4 scratch repo: 7/7 filters on cluster, `watch::tests` 39 passed.
- [ ] VM isolation probe fails to reach the internet.
- [ ] Golden rebuild once, then the age check skips.

---

## Rollback Plan

1. Remove the `victory-windows` label/podspec (Chunk 4) and `./windows` (Chunk 3); the PVC stays (`prune: disabled`), delete by hand if unwanted.
2. Remove the `kvm` device (Chunk 1).
3. Chunk 5: remove the Talos documents and apply control-1 (ask first).

---

## Process Instructions

- After completing each step, update the plan with the current status.
- Pause for user confirmation before proceeding to next step.
- Suggest the prompt for continuing to the next step.
- After the last step, make a final documentation pass. Once the plan's contents are consolidated into existing docs, remove the plan file; if no relevant docs exist, rework the plan into a reference document.

**Important**: Every prompt should verify the branch and worktree before doing any work.

---

## Review Report (2026-11-29, Opus review subagent)

- CRIT-1 [FIXED] `readonly=on` with `-snapshot` fails ("Block node is read-only", reproduced by the reviewer): dropped; read-only PVC mount + `TMPDIR=/shared`.
- HIGH-1 [FIXED] Chunk 5 depended on Chunk 3's image, which can't exist in the fallback case: Chunk 5 installs its own disk.
- HIGH-2 [FIXED] Rebuild cadence could miss the 180-day expiry: weekly run, 120-day threshold, stale-run alert.
- HIGH-3 [FIXED] Unsortable image tag: tag from the Dockerfile `ARG`, Renovate tracks the digest; check a manager covers `podSpecs` image strings.
- MED-1 [FIXED] device plugin only on control-1. MED-2 [FIXED] count 4. MED-3 [FIXED] generation dirs + atomic `current` symlink, key copied at job start. MED-4 [FIXED] no compression, boot-test the shipped file. MED-5 [FIXED] trixie base: add nodejs/jq/curl, preinstall Rust 1.100.1. MED-6 [FIXED] CronJob egress CNP. MED-7 [FIXED] +11-day activation check. MED-8 [FIXED] workflow timeout 45. MED-9 [FIXED] documented: single-user instance, accepted.
- LOW-1 [FIXED] delete Panther unattend.xml. LOW-2 [FIXED] flock. LOW-3 [FIXED] cite boot.sh. LOW-4 noted (homelab-optional covers it). LOW-5 [FIXED] raw CronJob.
- AMB-1..6, PIT-1..4 [FIXED] inline (exact cargo/jq command, generation naming, merge step, volume spec, ssh loop, trap kill, `C:/ts.exe`, cscript slmgr, final QEMU line in the local test).
- Reviewer evidence: `/dev/kvm` is `crw-rw-rw-` on control-1, `kvm_amd nested=1`, 16.3 GB available memory; the plugin keeps podspec volumes/resources (`k8s_pod.go`).
