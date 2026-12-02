# Weekly GPU window for recognize on the RTX 2070 Implementation Plan

**Created:** 2026-12-01
**Status:** In Progress (review 2: 0 CRIT; HIGH/MED fixed in place)
**Complexity:** Medium
**Estimated Chunks:** 3
**Branch / worktree:** `feat/gpu-ondemand-2070` in `.claude/worktrees/gpu-ondemand`

---

## Overview

control-1's RTX 2070 (8 GiB) is full: the llama.cpp models hold ~6 GiB, so Nextcloud's `recognize_backend` ExApp fits only its face model and OOMs loading the image and video models. recognize only needs to run about weekly (owner). Once a week, in a night with no measured decision traffic, a CronJob scales `decision` (4 GiB) to 0 and Nextcloud's cron enables `recognize_backend`, which then has ~5.7 GiB. Before morning, recognize is disabled and decision comes back.

---

## Measured baseline (2026-12-01)

Every number comes from a command run in the planning session. Rerun them before relying on them.

| Pod | VRAM (MiB) | Busy min / 7 d | process start → "model loaded" | pod start → Ready (30 d) |
|---|---|---|---|---|
| decision | 4094 | 475 | 37.7 s | 41–69 s |
| embeddinggemma-2 | 1390 | 1593 | 44.5 s (cold boot, 3 concurrent) | mostly 10–30 s |
| bge-reranker-v2-m3 | 510 | 418 | 18.9 s | mostly 10–30 s |
| recognize_backend (faces only) | 1764 | n/a | buffalo_l 27 s | n/a |

- VRAM: `kubectl -n <ns> exec deploy/<d> -c <container> -- nvidia-smi --query-compute-apps=used_memory --format=csv,noheader`.
- Busy minutes: per-minute `sum(rate(llamacpp:prompt_tokens_total{namespace="ai",pod=~"<m>-.*"}[2m])) > 0`, `query_range` step 60 over 7 d.
- Callers of decision: the inkling-2-mini-auto effort callout (p50 0.048 s, docs/nvidia-gpu-control-1.md:166) and 8-ball (~40 requests/7 d, `eightball_backend_request_duration_seconds_count{endpoint="decision"}`).
- decision busy minutes between 00:00 and 07:00 local, by weekday: Mon 11, Tue 33, Wed 0, Thu 0, Fri 0, Sat 0, Sun 19. 8-ball: Mon 4, Tue 4, Sun 6, others 0. This is only one week of data, so Chunk 3 re-checks it before the first window.
- Rejected design, kept for the record: an llmkube ModelPool with on-demand decision. Only 8-ball would load decision (resident ~5 % of the week). Auto-effort would run on its fallback ~95 % of the time, because callouts are too short for the pool's 30 s idle poll, and 8-ball `ask` (20 s deadline) would fail on every cold load.

---

## User Stories

### US-1: Weekly faces and tags

**As** the owner **I want** recognize_backend to run all four task types once a week **so that** Memories gets faces and tags without OOM failures.

#### Acceptance Criteria

- [ ] Per window, `php occ taskprocessing:task:list --appId=recognize -s 1 --output=json` shrinks toward `[]` (across several windows for the first backlog), status 3 grows, status 4 stays at its pre-window count, and the ExApp log has no `CUDA out of memory` at model load. (The `oc_recognize_queue_*` tables empty as soon as tasks are scheduled, so they say nothing about progress.)
- [ ] No `recognize:%` task is left in status 2 (running) when recognize is disabled.

### US-2: decision unaffected outside the window

**As** the owner **I want** decision always on outside the window **so that** auto-effort and 8-ball behave as today.

#### Acceptance Criteria

- [ ] Sunday 07:00 local: `kubectl -n ai get isvc decision` is Ready, `nvidia-smi` shows its 4 GiB again, and an auto-effort chat is routed by decision, not the fallback.
- [ ] During the window, an auto-effort chat is answered via the fallback, timed: well under 1 s extra.

---

## Technical Analysis

### New Files

| File | Purpose |
|------|---------|
| `kubernetes/apps/ai/llmkube/models/gpu-window.yaml` | ServiceAccount, Role, RoleBinding and two CronJobs that scale the `decision` InferenceService 0 ↔ 1, following `kubernetes/apps/ai/toolhive/app/vmcp-restart.yaml` |

### Modified Files

| File | Changes |
|------|---------|
| `kubernetes/apps/ai/llmkube/models/kustomization.yaml` | add `gpu-window.yaml` |
| `kubernetes/apps/gpu-operator/gpu-operator/app/prometheusrule.yaml` | `HighGpuUsage`: exempt the recognize window like pearl-miner |
| `kubernetes/apps/default/nextcloud/app/scripts/cron.sh` | enable/disable `recognize_backend` for the window |
| `docs/nvidia-gpu-control-1.md` | "Weekly recognize window" section with measured numbers |

### Conventions Checklist

- [ ] Image digests from upstream; reuse vmcp-restart's pinned `registry.k8s.io/kubectl` (Renovate-managed)
- [ ] `bash .agents/skills/pr-review/scripts/validate-pr.sh`; `mise exec -- shuck check` on cron.sh; `mise exec -- kustomize build`
- [ ] Ask before push, reconcile and every live action

---

## Decisions & Trade-offs

### Decision 1: Weekly window, not on-demand pooling

**Chosen:** scale decision 0 ↔ 1 on a schedule. The owner needs recognize about weekly, and the pool design breaks auto-effort (see baseline). No ModelPool, placeholder or router.

### Decision 2: Window Sunday 01:00–07:00 local (`timeZone: ${TIMEZONE}` = Europe/Brussels)

Owner's pick (2026-12-01) after the 30-day re-check. No night is empty: decision plus its predecessor d3-nano, busy minutes 01:00–07:00 local over 4 weeks (since 2026-11-02, `llamacpp:prompt_tokens_total{pod=~"(decision|d3-nano)-.*"}`, step 120): Sun 94, Thu 104, Mon 110, Fri 116, Wed 126, Sat 128, Tue 150. Sunday costs ~24 busy minutes per window on the auto-effort fallback.

### Decision 3: cron.sh follows decision, not the clock alone

Enable recognize only when all of these hold: it is Sunday local, before 06:30, and `curl` to `decision.ai.svc.cluster.local:8080/health` exits 7 (connection refused, meaning decision is scaled down). Anything else means disable. The disable waits while a `recognize:%` task is running (status 2), with a hard cutoff at 06:45 local, so the 07:00 scale-up lands after recognize has freed its VRAM. The day guard keeps a decision crash or restart on any other day (control-1 resets ~16×/90 d) from enabling recognize.

### Decision 4: Known costs

- Auto-effort runs on its default-effort fallback for 6 h a week, and 8-ball `ask` fails in the window (0 measured use then).
- While the ExApp is disabled, recognize logs `Failed to schedule …` each cron run (`AbstractTaskProcessingClassifier.php:87-91`). Files stay queued. Do not toggle `recognize taskprocessing.enabled`: that switches back to the Node backend.
- New uploads get faces and tags up to a week late.
- Failure mode: if cron.sh cannot run around 06:45 (Nextcloud down, Job Pending), the ExApp keeps its VRAM and decision fails to load at 07:00. Detection: `NvidiaVramLow` and decision not Ready. Fix: `occ app_api:app:disable recognize_backend`, then delete the decision pod. Chunk 3 writes this into the runbook.

---

## Dependencies

### Prerequisites

- [x] Before Wave 1: 30-day night traffic re-check done; owner picked Sunday (Decision 2).
- [ ] #7503 and #7529 merged (HaRP, `/exapps/` route): done.
- [ ] decision.yaml sets no `replicas` (`grep -n replicas kubernetes/apps/ai/llmkube/models/decision.yaml` is empty), so Flux does not undo the CronJob's scale. The isvc has a `scale` subresource (llmkube's guide uses `kubectl scale isvc`).
- [ ] pearl-miner: its KEDA trigger is solar-gated, so it does not start at night, and it is paused live-only (annotations, not in Git). No change; Chunk 3 confirms `kubectl -n web3 get deploy pearl-miner` stays at 0 in the window.

---

## Execution Plan

### Progress Tracker

#### Wave 1 (parallel) — Manifests and script

- [x] Chunk 1: decision scale CronJobs + RBAC
- [x] Chunk 2: cron.sh recognize window

#### Wave 2 (sequential) — Live

- [ ] Chunk 3: first window, measurement, backlog, docs (depends on Chunks 1, 2)

### Wave Conflict Matrix

| Chunk | Write Set | Dependencies | Wave |
|-------|-----------|--------------|------|
| 1 | llmkube/models/{gpu-window,kustomization}.yaml, gpu-operator/app/prometheusrule.yaml | None | 1 |
| 2 | nextcloud/app/scripts/cron.sh | None | 1 |
| 3 | docs/nvidia-gpu-control-1.md, this plan | Chunks 1, 2 live | 2 |

---

### Chunk 1: decision scale CronJobs + RBAC

**Status:** Complete · **Wave:** 1 · **Complexity:** Low

#### Scope

- `kubernetes/apps/ai/llmkube/models/gpu-window.yaml` (new), `kubernetes/apps/ai/llmkube/models/kustomization.yaml`

#### Detailed Steps

1. Copy vmcp-restart.yaml's structure: ServiceAccount `gpu-window`; Role with `apiGroups: ["inference.llmkube.dev"]`, rules `inferenceservices/scale` `get, patch` and `inferenceservices` `get`, both `resourceNames: ["decision"]`; RoleBinding.
2. Two CronJobs with vmcp-restart's pod spec, securityContext and image digest, `timeZone: ${TIMEZONE}`:
   - `gpu-window-open`: `schedule: "0 1 * * 0"`, args `scale`, `inferenceservice/decision`, `--replicas=0`.
   - `gpu-window-close`: `schedule: "0 7 * * 0"`, args `scale`, `inferenceservice/decision`, `--replicas=1`.
   - `concurrencyPolicy: Allow` (idempotent, as vmcp-restart argues), `startingDeadlineSeconds: 3600`, `backoffLimit: 2`, `activeDeadlineSeconds: 300`.
   - Comment the why on `gpu-window-close`: a missed close leaves decision off until someone scales it, which CronJobNotScheduled and KubeJobFailed alert on.
3. Add the file to `kustomization.yaml`.
4. `HighGpuUsage` in `kubernetes/apps/gpu-operator/gpu-operator/app/prometheusrule.yaml`: extend its `unless` with `or on() (sum(kube_deployment_spec_replicas{namespace="nextcloud-exapps",deployment="nc-app-recognize-backend"}) > 0)`, next to the pearl-miner exemption.
5. Comment on both CronJobs that cron.sh's DOW/HM checks must match these schedules.

#### Verification

- [ ] `mise exec -- kustomize build kubernetes/apps/ai/llmkube/models` renders; validate-pr.sh passes.
- [ ] After merge (ask first): `kubectl -n ai auth can-i patch inferenceservices/decision --subresource=scale --as=system:serviceaccount:ai:gpu-window` → yes.
- [ ] Running either job by hand outside the window is a live outage of decision: only with the owner's OK, in Chunk 3.

#### Files Changed Summary

```text
feat(llmkube): free the 2070 weekly for recognize by scaling decision to 0
```

---

### Chunk 2: cron.sh recognize window

**Status:** Complete · **Wave:** 1 · **Complexity:** Medium

#### Scope

- `kubernetes/apps/default/nextcloud/app/scripts/cron.sh`

#### Detailed Steps

1. After `cron.php`, add a block. Runs every 5 min, ~1 min each (2026-12-01, `kubectl -n default get jobs | grep cron`); the 02:xx UTC daily block runs longer. Also fix the existing stale "~9min" comment in cron.sh.
   - `DOW=$(TZ=Europe/Brussels date +%u)`, `HM=$((10#$(TZ=Europe/Brussels date +%H%M)))`. Write the zone literally (the `nextcloud-scripts` ConfigMap has `kustomize.toolkit.fluxcd.io/substitute: disabled`, so `${TIMEZONE}` would stay literal). Comment that DOW/HM must match gpu-window.yaml's schedules.
   - `rc=0; curl -s -m 3 -o /dev/null http://decision.ai.svc.cluster.local:8080/health || rc=$?`.
   - open = `DOW == 7 && HM >= 100 && HM < 630 && rc == 7`.
   - Current state: `state=$(php occ app_api:app:list) || state=error`; enabled = it contains `recognize_backend` and `[enabled]`. Call enable/disable only when the state differs (re-enabling may redeploy and drop loaded models; unverified).
   - open and disabled → `timeout 300 php occ app_api:app:enable recognize_backend` (enable waits for the pod).
   - not open and enabled → running check: `out=$(php occ taskprocessing:task:list --appId=recognize -s 2 --output=json) || out=error`. Running = `out` is not `[]` (an error counts as running), ignoring tasks whose last update is older than 30 min (stale). Running and `DOW == 7 && HM < 645` → skip until the next run; otherwise `php occ app_api:app:disable recognize_backend`.
   - No `x=$(cmd | grep -c ...)`: under `set -euo pipefail` a zero count exits the script and skips `exit "$cron_status"`.
2. Every `occ` call only warns on failure (`|| echo "WARNING: ..." >&2`) and never changes `cron_status`.
3. Comment the why: the backend never unloads models, so scaling to 0 is the only way to free its VRAM, and decision returns at 07:00.

#### Verification

- [ ] `mise exec -- shuck check kubernetes/apps/default/nextcloud/app/scripts/cron.sh`; validate-pr.sh passes.
- [ ] Dry run in the live pod (ask first): copy to `/tmp`, replace the `occ app_api` calls with `echo`, run as www-data with `DOW`/`HM` forced to an open and a closed value. Check `command -v curl` and `TZ=Europe/Brussels date` there.

#### Files Changed Summary

```text
feat(nextcloud): run recognize_backend in the weekly GPU window
```

---

### Chunk 3: First window, measurement, backlog, docs

**Status:** Not Started · **Wave:** 2 · **Complexity:** Medium

#### Detailed Steps (each live action: ask first)

1. First window (scheduled, or a manual run with the owner's OK): record per-model VRAM as each task type first loads (`nvidia-smi --query-compute-apps` in the ExApp), and the throughput per task type from the ExApp log (`Task N done in Xs`, 256 files per task).
2. Budget: all four models must fit 8192 − 1390 − 510 − 512 (`NvidiaVramLow` threshold) − 256 MiB margin ≈ 5.4 GiB; an arena that grows during the window would otherwise trip the alert. If they don't, re-register the ExApp with a smaller `RECOGNIZE_VIDEO_MODEL` / `RECOGNIZE_IMAGE_MODEL` (admin_manual/ai/app_recognize.html) and pick the models with the owner.
3. Backlog at 2026-12-01: ~12,000 images, ~950 videos, ~3,100 audio files. Estimate the windows needed from the throughput; if more than ~3, propose a one-off longer window to the owner.
4. Requeue the files of the failed status-4 tasks from 2026-12-01 (14 at review time). `occ recognize:recrawl` may re-queue the whole library; check what it does first, and prefer re-queueing only those files.
4a. Rollout of Chunk 2: merge when `php occ taskprocessing:task:list --appId=recognize -s 2` is `[]`, because the first post-merge run outside the window disables the ExApp and strands a running task.
5. Check US-2 at 07:00: decision Ready, auto-effort routed by decision.
6. Separate issue: the Hugging Face download `OSError 90 'Message too long'` from 2026-12-01. If downloads keep failing, investigate MTU on its own.
7. Docs: add a "Weekly recognize window" section to `docs/nvidia-gpu-control-1.md`: schedule, measured VRAM and throughput, how to run a window by hand, and the failed-close runbook (Decision 4).

#### Verification

- [ ] US-1 and US-2 criteria checked with command output.

---

## Testing Strategy

### E2E Verification

- [ ] Sunday 01:00–07:00: decision at 0 replicas, ExApp 1/1, queues draining, no load OOM.
- [ ] Before 07:00 Sunday: `kubectl -n nextcloud-exapps get deploy nc-app-recognize-backend` shows 0 replicas (or the Deployment is gone). Then at 07:00 decision is Ready, and auto-effort and 8-ball work.

---

## Rollback Plan

1. Revert Chunk 1. If a window is open at the time, `kubectl -n ai scale inferenceservice decision --replicas=1` (ask first).
2. Revert Chunk 2. Then `occ app_api:app:disable recognize_backend`, or leave it enabled with faces only (`occ config:app:set recognize {imagenet,movinet,musicnn}.enabled --value=false`).

---

## Process Instructions

- After completing each step, update the plan with the current status.
- Pause for user confirmation before proceeding to next step.
- Suggest the prompt for continuing to the next step.
- After the last step, make a final documentation pass. Once the plan's contents are consolidated into existing docs, remove the plan file; if no relevant docs exist, rework the plan into a reference document.

**Important**: Every prompt should verify the branch and worktree before doing any work.

---

## Review Reports

### Review 1 (ModelPool design, 2026-12-01)

CRIT-1 (8-ball `ask` 20 s deadline vs cold load) and CRIT-2 (callouts invisible to the 30 s idle poll; auto-effort on fallback ~95 %) led the owner to the weekly design ("recognize is only needed weekly"). Superseded.

### Review 2 (weekly design, 2026-12-01): 0 CRIT

Verified: scale subresource and replicas 0 → PhaseStopped (llmkube v0.10.19 controller), Flux does not own `replicas`, Cilium `service-no-backend-response=reject` (curl rc 7, callout fails fast), curl/timeout/zoneinfo in the Nextcloud image, `taskprocessing:task:list --appId -s --output=json`, task expiry 6 months, no alert targets decision, pearl-miner paused.

- HIGH-1 no safety net for a failed disable **[FIXED: failure mode + runbook]** · HIGH-2 set -e traps **[FIXED]** · HIGH-3 US-1 measured queue drain **[FIXED: TaskProcessing statuses]**
- MED-1 HighGpuUsage **[FIXED: exemption in Chunk 1]** · MED-2 enable/disable every run **[FIXED: state check]** · MED-3 rollout strands a running task **[FIXED: step 5a, stale filter]** · MED-4 budget on the alert edge **[FIXED: 256 MiB margin]**
- LOW-1 lower bound **[FIXED]** · LOW-2 two places for the window **[FIXED: cross-comments]** · LOW-3 recrawl scope **[FIXED]** · LOW-4 RBAC fine, no change
- AMB-1 re-check moved to prerequisites **[FIXED]** · AMB-2 cadence **[FIXED]** · AMB-3 ExApp check **[FIXED]** · PIT-1..3 **[FIXED]**
- Unverified, checked during execution: agentgateway `fallback` on a connect error (US-2), re-enable redeploy behaviour, ONNX arena growth.
