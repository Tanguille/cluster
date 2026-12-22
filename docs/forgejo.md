# Forgejo and Flux outage recovery

GitHub stays the normal authoring location. Forgejo keeps a native pull mirror of
`tanguille/cluster`, refreshed every 10 minutes, and after cutover Flux reads its
`main`. Until then Flux stays on GitHub.

- UI: `https://forgejo.${SECRET_DOMAIN}`, internal, HTTPS Git only, on its own gateway (`envoy-forgejo`).
- In-cluster Git: `http://forgejo.default.svc.cluster.local:3000/tanguille/cluster.git`.
- Kopiur backs up `/var/lib/gitea`, including the mirror settings.
- Only Git branches and tags are covered; issues, PRs and CI are not.

The mirror is read-only and follows GitHub exactly, including force pushes and
deletions. Keep `secret.sops.yaml` with the SOPS backup: `SECRET_KEY` must survive
restarts and restores.

## Setup

1. Create the administrator, saving the generated password straight to the
   password manager:

   ```bash
   mise exec -- kubectl -n default exec -it deployment/forgejo -- \
     forgejo admin user create --username tanguille --email YOUR_EMAIL \
     --admin --random-password --must-change-password
   ```

2. Sign in and change the password. Under **New Migration**, pick **Git**, enter
   `https://github.com/Tanguille/cluster.git`, name it `cluster`, keep it public
   and tick **This repository will be a mirror**.
3. Compare `git ls-remote --heads --tags` on both remotes, verify anonymous reads
   and source-controller access, and record a Kopiur snapshot.

## Flux cutover

Do not add `dependsOn: forgejo` to the root source or sync: that creates a
recovery dependency cycle.

1. Suspend only the `flux-instance` Kustomization, so Flux can't switch to a
   lagging mirror that still names GitHub.
2. In `flux-instance/app/helmrelease.yaml`, set `sync.url` to the in-cluster URL
   above and `sync.interval` to `5m`. Merge through GitHub.
3. Wait for the mirror, or use **Synchronize now**. Verify both `main` hashes match
   and source-controller can fetch the commit, then resume `flux-instance`.
4. Verify `GitRepository/flux-system` shows the Forgejo URL, Ready=True and the
   expected revision, and that a harmless GitHub commit reaches Flux.

## GitHub outage

If the cutover hasn't happened, Flux still reads GitHub and nothing below reaches
the cluster. First suspend the `flux-instance` Kustomization and its HelmRelease and
change the live FluxInstance sync URL to the in-cluster URL above. After step 1,
commit that URL on Forgejo before resuming them.

1. In the repository's settings, under **Danger Zone**, use **Convert to regular
   repository** and type `tanguille/cluster`. This is one-way.
2. Push and merge on Forgejo; Flux deploys `main`.
3. New installs and restarts can still fail if `ghcr.io` or other external
   dependencies are down.

## Return to GitHub

1. Inspect `git log --left-right --graph github/main...forgejo/main` and move all
   outage work to GitHub with normal pushes. Never force-push `main`.
2. Confirm GitHub `main` has the same content as Forgejo's, because Flux prunes to
   whatever the new mirror holds.
3. Delete the Forgejo repository and repeat setup steps 2 and 3. Flux keeps its last
   artifact until the mirror is back.

## If Forgejo is unavailable

Keep a fresh clone or Git bundle and the SOPS recovery material outside the
cluster. Kopiur restores the Forgejo PVC. For a full rebuild, revert the cutover in
the recovery checkout before bootstrapping.

On a running cluster, first make sure GitHub contains all deployed outage work:
stale history could revert workloads or prune resources. Suspend the
`flux-instance` Kustomization and its HelmRelease, change the live FluxInstance
sync URL back to GitHub, and persist that URL in Git before resuming. Patching
only the generated GitRepository is not enough.

## CI (Forgejo Actions)

Repositories hosted on Forgejo can run Actions on the cluster runner in
`kubernetes/apps/forgejo-runner/`. GitHub's CI is not mirrored; the `cluster`
mirror never runs Actions.

- Actions is opt-in: enable it under the repository's **Settings → Units**. New
  repositories and mirrors start without it.
- One runner, `cluster`, at instance scope, runs up to 3 jobs, each in its own pod
  in `forgejo-runner` (`hostUsers: false`, no service account token).
- Labels:
  - `ubuntu-latest`, `default`: 500m / 512Mi requested, 4Gi limit.
  - `rust`: control-1 only, 2 CPU / 4Gi requested, 8Gi limit, 30Gi workdir,
    `CARGO_BUILD_JOBS=4`, `CARGO_INCREMENTAL=0`.
- Jobs reach Forgejo on 3000, DNS on 53 and the cache proxy on 8089; internet
  egress is 80/443 only. No LAN, no kube-apiserver, no internal gateway routes.
  Plain `actions/checkout` works
  because jobs get the runner's in-cluster URL as `GITHUB_SERVER_URL`.
- `actions/cache` goes to the runner's cache server, a 50Gi ceph-block PVC without
  backup. Losing it costs one cold build.
- The runner uses a third-party plugin (`eleboucher/runner-k8s-plugin`), so a pod
  per job is possible. If that project dies, switch to the upstream runner with a
  rootless Docker-in-Docker sidecar; workflows keep their labels.

Rust workflow:

```yaml
on: [push, pull_request]
jobs:
  build:
    runs-on: rust
    steps:
      - uses: actions/checkout@v4
      - uses: https://github.com/dtolnay/rust-toolchain@stable
      - uses: https://github.com/Swatinem/rust-cache@v2
      - run: cargo build --locked && cargo test --locked
```

### Windows tests

`runs-on: victory-windows` runs Windows-only Rust tests on real Windows, with no Windows machine
involved. The job image `ghcr.io/tanguille/forgejo-windows-ci` (`docker/forgejo-windows-ci/`)
cross-compiles with `cargo xwin`. `win-test` then boots a throwaway Windows Server 2025 Core VM
(QEMU/KVM, 1 GiB, `-snapshot`, no network) from the golden image, copies the test exe in over SSH and
runs each filter. A filter fails when it errors or matches no test. Jobs run on control-1, the only
node with `squat.ai/kvm` and the golden PVC.

```yaml
on: [push, pull_request]
jobs:
  windows:
    runs-on: victory-windows
    steps:
      - uses: actions/checkout@v7
      - run: cargo fmt --all --check
      - run: cargo xwin clippy --target x86_64-pc-windows-msvc --workspace --all-targets --locked -- -D warnings
      - name: Windows tests
        run: |
          exe=$(RUSTFLAGS="-C target-feature=+crt-static" cargo xwin test --target x86_64-pc-windows-msvc \
            --locked --all-features --lib -p victory-gpu --no-run --message-format=json \
            | jq -r 'select(.profile.test == true) | .executable // empty')
          win-test "$exe" watch::tests host::card_steps::tests
```

- Bare `uses: owner/repo@ref` names resolve on github.com (`DEFAULT_ACTIONS_URL`), so GitHub-style workflows work
  as they are. On the previous default, data.forgejo.org, an action that site lacks (such as `actions/github-script`
  or `Swatinem/rust-cache`) failed the job in "Set up job" within a second, with `repository ... not found`.
- Build test binaries with `+crt-static`: Server Core has no `VCRUNTIME140.dll`, and a dynamic exe
  exits silently.
- The image has Node 26 LTS (from `node:*-trixie-slim`), so current `node24` actions run, such as
  `actions/checkout@v7`.
- Filters must be plain libtest paths (`[A-Za-z0-9_:]`); they run through `cmd.exe`.

The golden image is a Windows Server 2025 **evaluation** (180 days). The `forgejo-windows-golden`
CronJob checks weekly and rebuilds when the image is 120 days old. Its install VM activates the
evaluation online, and the job boot-checks the licence now and 11 days ahead before switching
`current`. A failed rebuild keeps its Job, so `KubeJobFailed` fires. To rebuild by hand:

```bash
mise exec -- kubectl -n forgejo-runner create job --from=cronjob/forgejo-windows-golden "golden-$(date +%Y%m%d%H%M)"
```

To rebuild an image that is still young, add `GOLDEN_FORCE=1` before the Job exists (a Job's pod
template cannot change after creation). Each run gets its own Job name:

```bash
mise exec -- kubectl -n forgejo-runner create job --from=cronjob/forgejo-windows-golden "golden-force-$(date +%Y%m%d%H%M)" \
  --dry-run=client -o yaml \
  | yq '.spec.template.spec.containers[0].env += [{"name": "GOLDEN_FORCE", "value": "1"}]' \
  | mise exec -- kubectl create -f -
```

#### Windows test internals

- **Why a VM, not Wine:** `cargo xwin` plus Wine runs most of VIctory's tests, but `watch::tests`
  asks the kernel for placeholder memory (`NtQueryVirtualMemory`, `PLACEHOLDER_RESERVATION`), which
  Wine does not report. Windows containers need a Windows host kernel, so a VM is the only option.
- **KVM:** `generic-device-plugin` exposes `/dev/kvm` as `squat.ai/kvm` (count 4: three job slots plus
  the rebuild). It works from `hostUsers: false` pods. Talos 1.15 `VirtualMachineConfig` was the
  fallback but was not needed: it is long-lived, has no per-run reset and is reached over the LAN.
- **Golden PVC layout** (`forgejo-windows-golden`, ceph-block, no backup): `iso/` (evaluation ISO plus
  its sha256), `gen-<timestamp>/{golden.qcow2,id_ed25519}`, and a `current` symlink switched
  atomically. Each build makes a fresh SSH key pair and a random Administrator password. The password
  only exists in plaintext briefly, in the build's work directory and in Windows Setup's Panther copy,
  which `setup.ps1` deletes. The account keeps it as its credential, but no one keeps a copy, so jobs
  reach the VM by key only. The previous generation is kept for jobs still reading it.
- **Build pitfalls, both fixed:** the inbox `OpenSSH-Server-In-TCP` rule does not cover the Public
  profile that QEMU's user network gets, so `setup.ps1` adds a `-Profile Any` rule. An offline install
  leaves the evaluation in a 10-day grace period, so the install VM has network and runs `slmgr /ato`.
  Job VMs stay offline.
- **Debugging a failed build:** run `build-golden` locally with the image, `--device /dev/kvm` and the
  templates from `app/windows/` mounted at `/templates`. If SSH never answers, add a QEMU
  `-monitor unix:...` socket and `screendump` the console: a logon screen means Windows booted and
  sshd is unreachable.
- **Measured (2026-12-01, control-1, nested):** golden build about 12.5 min (install 661 s), boot to
  SSH 12-19 s. A VIctory E2E job took about 3 min: test build 65 s, all 7 filters passed.

### Runner registration

The runner secret (`token`, `uuid`, `cache-secret`) is in
`forgejo-runner/app/secret.sops.yaml`. The uuid comes from the token, so to
register again, reuse the token from that secret:

```bash
TOKEN=$(mise exec -- sops -d kubernetes/apps/forgejo-runner/forgejo-runner/app/secret.sops.yaml | yq -r .stringData.token)
mise exec -- kubectl -n default exec deploy/forgejo -- \
  forgejo forgejo-cli actions register --name cluster --secret "$TOKEN"
```

If Forgejo lists the runner with no labels, restart the runner pod: it declares its
labels at startup, which fails while Actions is off.

Forgejo stores its settings in `app.ini` on the volume, so removing an env var does
not reset a value. Set the value explicitly instead, as `FORGEJO__actions__ENABLED`
does.
