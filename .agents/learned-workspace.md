# Learned Workspace Facts

**When to use:** HTTPRoute, ToolHive, MCPServer, Flux substituteFrom, cluster-secrets, app-template, kopiur, openebs-hostpath, Talos, Cilium, NFS, Reloader, in-cluster URL, CNPG, Rook, or continual learning.

Stable, non-sensitive facts about this cluster and tooling.

- For continual learning, update `.agents/learned-preferences.md` or this file; keep full detail in `.agents/` rather than `AGENTS.md`.
- Use in-cluster service URLs (e.g. `http://service.namespace.svc.cluster.local:port`) for pod-to-pod calls to avoid external DNS or hairpinning.
- Internal HTTPRoutes use parentRef name `envoy-internal`; k8s-gateway serves DNS for routes attached to that gateway.

## ToolHive / MCP

- MCPServer secret-backed env vars use `spec.secrets` with `targetEnvName`; `env[].valueFrom` is unsupported. Transport values are `streamable-http` (e.g. `talos-mcp`) or `stdio` (e.g. `ghostfolio`) — never `streamablehttp`.
- VMCP session storage uses Redis at `dragonfly.database.svc.cluster.local:6379`.

### GitHub (`github_*`)

All agents route GitHub work here when the tools are available, via `call_tool` with
`tool_name = github_<name>` (prefix mandatory) and backend params inside `parameters`. The Hermes
box has no `gh`/`GITHUB_TOKEN`, so there it is the only route.

| Job | Tool |
|---|---|
| Commit several files to a branch (FULL contents, 1 commit/call) | `github_push_files` — `branch`, `files: [{path, content}]`, `message` |
| Commit one file to a branch (FULL contents) | `github_create_or_update_file` — `path`, `content`, `message`, blob `sha` when updating |
| Delete a file | `github_delete_file` |
| New branch | `github_create_branch` |

- Read current contents before pushing (worktree, or `get_diff`/`get_files`, or raw.githubusercontent.com).
- `push_files` and `create_or_update_file` bypass local hooks; for code changes verify in a worktree first.
- Degraded envelope: check `agent.log` first ("unknown argument" = cron model-routing bug, not
  outage), then `~/.hermes/scripts/toolhive_retry.py call <tool> <json>` — flags BEFORE positionals;
  its SDK client crashes on large payloads even when the server succeeds, trust the raw HTTP
  fallback it prints.
- CI triage: `github_actions_list` (`list_workflow_runs`/`list_workflow_jobs`), `github_actions_get`
  (`get_workflow_run`), `github_get_job_logs` (`run_id` + `failed_only` + `return_content`),
  `github_actions_run_trigger` (`rerun_failed_jobs`, needs Actions write; the gateway PAT is meant to
  have read only, so rerun via `gh` below); the `actions` toolset comes from the entry's
  `X-MCP-Toolsets` header. For reruns, or if `find_tool` lacks these tools, ssh-gh fallbacks (server = fish, NO heredocs; one-liners only):
  `gh run view <id> --repo Tanguille/cluster --log-failed` · `gh run rerun <id> --repo Tanguille/cluster --failed` · `gh run list --branch main --limit 1`.
- Last resort (conflict resolution only): worktree commit → `git bundle` → `scp` to server → push
  from `~/cluster` (authed gh).

## Talos

- Talos kernel arguments belong in `schematic.yaml`; existing nodes only get them through an upgrade to the new schematic's Factory installer.
- Large Talos `/var/lib/containerd` usage is often old image layers. Kubelet image GC runs at the Talos 1.15 defaults (75/65) plus `imageMaximumGCAge` in `talos/cluster.yaml.j2`; confirm Talos apply mode before assuming a reboot is unnecessary.

## Storage

- With `ceph-block` RWO storage, use Deployment strategy `Recreate`; RollingUpdate is unsupported.
- The app-template chart defaults to `Recreate`. If it emits `rollingUpdate` too, fix the chart, postRenderer, or patch.
- `openebs-hostpath` does not enforce PVC size; the node disk is the only limit, so a volume holding more than its request is not an overflow.
- The shared kopiur SnapshotPolicy's `sourcePathOverride: /data` is the path recorded in the snapshot identity, not the app's mount path: the mover mounts the PVC itself, so apps mounting it elsewhere (`/app/data`, `/config`) are backed up.
- CSI `readAffinity` is on: never run a node below Linux 7.3.4 (libceph `d6c7a5fcd088`; reason in the rook-ceph cluster HelmRelease), including a node held back by the tuppr nodeSelector.

## Networking

- Cilium runs without its L7 DNS proxy, so `toFQDNs` egress is unavailable; downloads from CDN hosts take `world` egress on 80/443.
- An `nfs:` pod volume is mounted by the kubelet in the node's network namespace, so pod network policies (`deny-lan-egress` included) do not apply to it.

## Flux

- Flux `postBuild.substituteFrom` replaces `${...}` in rendered manifests. Escape literals with Flux/Kustomize `$$` patterns, or Flux may empty unintended matches.
- The cluster-apps patch (`kubernetes/flux/cluster/ks.yaml`) gives every child Kustomization `substituteFrom` cluster-settings and cluster-secrets, so `${SECRET_DOMAIN}` resolves in all child output, `configMapGenerator` data included.

## app-template

- A workload is named after the release alone when it has one controller (`opencode`, not `opencode-app`); the controller name is appended only with several controllers.
- `automountServiceAccountToken` defaults to `false`; an app that omits it mounts no token.
- A route without `rules` gets its backend from the service matching the route identifier.
- A `persistence` entry without `globalMounts` or `advancedMounts` mounts at `/<key>` in every container (`configMap` and `secret` volumes read-only).
- A `chartRef` to `app-template` needs no `namespace`: the OCIRepository exists in every app namespace.
- Chart-made `configMaps` roll the pod through a `checksum/configMaps` annotation over their `data` (not `binaryData`); Reloader is only for ConfigMaps and Secrets made outside the chart.
- Images are pinned as `tag: <version>@sha256:<digest>` in every chart, also where the chart has a `digest` field, so Renovate bumps both in one value.

## CNPG

- CNPG ignores `priorityClassName` in its pod diff; roll it out with the `kubectl.kubernetes.io/restartedAt` annotation on the Cluster. Flux strips a kubectl-set annotation within minutes; the suspend/annotate/resume sequence is in `docs/useful_commands.md` § PostgreSQL (CNPG).
- CloudNativePG postgres16 and the barman-cloud plugin run in namespace `database`. The plugin Deployment is `barman-cloud-plugin-barman-cloud`; its Service is `barman-cloud`. To re-add an instance after its join job was deleted, delete its PVC and force-reconcile.

## Operations

- Annotate relevant deployments with Reloader (e.g. `reloader.stakater.com/auto: "true"`) so pods restart when referenced ConfigMaps or Secrets change.
- Memory requests sit just below the 7-day average of working set minus active file cache and round down (64Mi steps below 1Gi; pods averaging under 64Mi use powers of two, floor 8Mi), so a request under the average its comment cites is intended; limits cover the peak. Comment only deviations, not the rule. Never lower a request that feeds a runtime setting (grep `resourceFieldRef` and `requests.memory`: Ceph OSD `osd_memory_target`, konflate `GOMEMLIMIT`), and skip changes that restart a node-wide DaemonSet for a small gain.
- For one-shot privileged pods, use a YAML manifest and `kubectl apply -f`; complex `kubectl run --overrides` JSON is unreliable. Delete an existing pod before reapplying because pod specs are largely immutable.
- Follow KISS principles; avoid init containers or extra complexity unless needed.
- Drain safety: PDB, DaemonSet, node-pinned and drain-role pods run at `homelab-critical` (why: `kubernetes/apps/kube-system/priorityclass.yaml`); the `DaemonSetPodWithoutPriorityClass` alert catches unclassed DaemonSets.
