---
name: rook-ceph-upgrade
description: >-
  Plan and carry out safe Rook-Ceph upgrades in this cluster: the Rook operator, CSI drivers,
  Ceph daemons and Helm chart ordering.

  user: "upgrade Rook" → check compatibility and health, then follow the chart order below
  user: "bump Ceph" → check the kernel floor, then follow the Ceph image upgrade
  user: "can I merge this Rook/Ceph PR" → run the checks under "Before proposing a version change"

  Use when changing Rook, ceph-csi or Ceph versions.
compatibility: Requires `kubectl` access to the cluster and `gh` for the upstream charts and release notes; applying to the cluster needs user approval per AGENTS.md.
---

# Safely upgrade Rook-Ceph

Use this skill when planning or performing a Rook version upgrade, a Ceph version upgrade, or both. Rook is the management layer; Ceph is the storage data layer. Keep their compatibility and upgrade procedures distinct, even when a change request combines them.

## Before proposing a version change

1. Inspect the cluster's actual deployment method, current versions, values, Flux reconciliation order, storage topology, and known health exceptions. This cluster runs Flux GitOps: the three releases are the `rook-ceph` HelmRelease (operator chart, `kubernetes/apps/rook-ceph/rook-ceph/app/`), the `ceph-csi-drivers` HelmRelease (`kubernetes/apps/rook-ceph/rook-ceph/csi/`), and the `rook-ceph-cluster` HelmRelease (`kubernetes/apps/rook-ceph/rook-ceph/cluster/`), all in `kubernetes/apps/rook-ceph/`; values are inline in each `helmrelease.yaml`.
2. Read the official Rook upgrade guide for the exact source and target Rook releases, the Ceph upgrade guide for the exact Ceph source and target releases, and intervening release notes. Do not infer a supported major-version path from the current `latest` docs. Use official Rook and Ceph images and supported release paths only.
3. Confirm that the target Rook release supports the cluster's Kubernetes version, the target Ceph release is supported by that Rook release, and the selected Helm charts and CSI images are compatible. Review release-specific requirements for CRDs, RBAC, storage class changes, custom CSI images, kernel requirements, mgr modules, RGW, and enabled Ceph features. Follow any required intermediate releases; do not skip them.
4. Establish a health baseline before changing anything: Ceph status and detailed health, monitor quorum, active/clean PGs and recovery/backfill state, OSD availability, daemon versions, CSI pod health, and all storage-consuming workloads. Confirm recent recoverable backups and that the maintenance window can tolerate brief storage interruptions.

If Ceph reports `HEALTH_ERR`, the cluster is recovering, monitor quorum is unstable, OSDs are unexpectedly down, or storage consumers are not steady, stop and resolve that condition before upgrading. A configured bypass such as `skipUpgradeChecks: true` is not evidence that the cluster is healthy. Compare the post-change health against the baseline; do not mistake pre-existing warnings for a clean health check, and do not ignore new warnings because an old one is present.

## Upgrade order

For the Helm installation used in this cluster, use the Rook-documented chart order and let each stage converge before starting the next:

1. **`rook-ceph` chart** — upgrades the Rook operator and its `ceph-csi-operator` subchart, and applies chart-managed common resources and CRDs.
2. **`ceph-csi-drivers` chart** — align the CSI driver chart and any explicitly pinned custom CSI images. Preserve the established driver names, namespace prefix, and values; a mismatch can break provisioning and mounts.
   The chart must stay compatible with the `ceph-csi-operator` subchart that the `rook-ceph` chart bundles: read the dependencies in that chart's `Chart.yaml` at the target tag and report any version gap (`ceph-csi-lockstep` in `.kritika.yaml`).
3. **`rook-ceph-cluster` chart** — apply the cluster chart and CephCluster configuration. If this also changes `cephVersion.image`, it starts the separate rolling Ceph daemon upgrade described below.

Flux enforces this order: in `kubernetes/apps/rook-ceph/rook-ceph/ks.yaml`, `rook-ceph-csi` depends on `rook-ceph` and `rook-ceph-cluster` depends on `rook-ceph-csi`, each with `wait` or health checks. Separate changes still make a failure easier to place, so prefer them for minor or major versions and check each stage before the next. Preserve Git as the source of truth; avoid ad hoc live patches that Flux will revert unless the documented procedure explicitly requires one and the Git configuration is updated to match.

For a **Rook-only upgrade**, keep the Ceph image unchanged while the Rook and CSI stages converge, then apply the compatible cluster chart update. For a **combined Rook and Ceph upgrade**, complete and verify the Rook/CSI stage first; then change the Ceph image in the cluster configuration as a separately observable stage. For a **Ceph-only upgrade**, do not bump Rook unnecessarily; use the Ceph upgrade procedure supported by the currently installed Rook version.

## Ceph image upgrade

1. Use the exact Ceph upgrade path documented for the installed Rook release. Respect required intermediate Ceph major versions and any release-specific feature or configuration steps. Pin a full Ceph version and build tag for production rather than a moving major tag.
2. Change the desired Ceph image through the declared CephCluster/Helm configuration. The Rook operator rolls daemons one at a time, checking conditions such as monitor quorum and clean PGs before continuing. Do not force-restart Ceph daemons or run node drains/reboots concurrently.
   First check every node's kernel against the floor noted at `csi.readAffinity` in `cluster/helmrelease.yaml` (libceph `d6c7a5fcd088`, Linux 7.3.4+). On older kernels Ceph v21 rejects the replica-read flag on CephFS writes and files read back as zeros, and no CI check catches it.
3. Keep the toolbox image aligned with the Ceph version as required by the Ceph upgrade guide. The toolbox is not necessarily upgraded by the operator; check how this cluster declares it and update it through Git-managed configuration.
4. Watch reconciliation until all Ceph daemons report the target version and the `rook-ceph-cluster` HelmRelease is Ready: if its `timeout` runs out first, Flux rolls Ceph back. Verify cluster health, quorum, PG state, OSD availability, CSI controllers and node plugins, and representative block and object-storage I/O before closing the change.

## Stop and recovery conditions

Pause further stages if quorum is lost, PGs become inactive or unexpectedly degraded, an OSD or manager repeatedly crashes, daemon rollout stalls, CSI pods fail, or workloads report mount/provisioning errors. Collect operator and daemon events/logs and compare with the pre-upgrade baseline; follow the exact release's troubleshooting guidance before proceeding. Do not start the next chart/image stage while the current one is incomplete. Do not assume an in-place downgrade is safe after Ceph has upgraded its on-disk features; use the documented recovery procedure and backups.

Do not delete or recreate a StorageClass just because an upgrade guide mentions an immutable parameter change. First verify that the exact target release requires it, assess the impact on new provisioning, and follow the release-specific migration steps. Existing PV behavior and StorageClass recreation safety are specific to the change.

## Repository-specific references

- Rook operator, CSI driver, and cluster HelmReleases: `kubernetes/apps/rook-ceph/rook-ceph/` (`app/`, `csi/`, `cluster/`)
- Drive and storage notes: `docs/drives.md`, `docs/storage_benchmarks.md`

## Official documentation

- [Rook upgrades](https://rook.io/docs/rook/latest/Upgrade/rook-upgrade/): use the guide matching the actual source and target versions; the current Helm order is operator, CSI drivers, then cluster chart.
- [Ceph upgrades](https://rook.io/docs/rook/latest/Upgrade/ceph-upgrade/): supported Ceph versions, rolling daemon procedure, toolbox image, and health verification.
- [Ceph CSI drivers](https://rook.io/docs/rook/latest/Storage-Configuration/Ceph-CSI/ceph-csi-drivers/): driver names, namespace prefixes, and compatibility context.
