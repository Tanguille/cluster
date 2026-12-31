# Radiance KTQ HTTP test session for PR #8444

Status: in progress. A vs B complete (2026-12-28 22:44 to 2026-12-29 00:05), documented in PR #8501. Dashboard URL fixed in PR #8502. Upstream published the ABI 54 bundle `ktq-2.14.0-r0.7.15` at 2026-12-29 00:03 UTC and closed issue #682; its manifest reports `radiance_abi: 54`, and the gfx1201 tarball (151,521,277 bytes) verified against sha256 `856f69b9...6a8b2b` in `/tmp/radiance-ktq-r0.7.15`. The initial #8444 draft at `7b4b14cee5` had conflicts and 8 open threads. The local 2.13.0/r0.7.10 candidate and planned r0.7.15 test were superseded for Arm C. Production still serves stock weights.

## Arm C — uncensored Muse tier sweep

Completed 2026-12-29 20:25 to 21:18 CET in the approved window (evidence in `/tmp/ktq-r0717.3aIMKk`, Radiance 2.14.0 `4ffffc0f…571b2`, KTQ bundle `ktq-2.14.0-r0.7.17`, plugins from `/m/plugins` on the `ktq-r0717-bench` PVC). Three Muse 1.5 30B uncensored KTQ v1 (`af9a046c`) dflash2 tiers (m470, m545, m595), each run with its production config (kv i8, `flex.kv.min-tokens: 1048576`, 262144 ctx, 8 seqs, 4096 MiB prefix cache, speculative decoding on) through the loopback port-forward. Production restored and verified after the window.

| Tier | Weights | Weights VRAM | KV cache | Full-length seqs at 262144 | Sampled VRAM (bench / prod) | C1 agg tok/s | C8 agg tok/s | C16 agg tok/s | C1 median decode tok/s | BFCL | HumanEval+ | MBPP+ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| m470 | 24.69 GB | 16.91 GiB | 11.06 GiB | 6.4 | 30.35 / 30.34 GiB | 108.64 | 238.44 | 224.93 | 132.75 | 38/40 (95.0%) | 17/17 | 29/37 |
| m545 | 27.11 GB | 19.17 GiB | 8.91 GiB | 5.2 | 30.32 / 30.32 GiB | 91.96 | 212.27 | 216.10 | 115.58 | 39/40 (97.5%) | 17/17 | 31/36 |
| m595 | 28.65 GB | 20.59 GiB | 7.48 GiB | 4.3 | 30.87 / 30.32 GiB | 90.16 | 219.08 | 215.90 | 111.27 | 39/40 (97.5%) | 17/17 | 28/34 |

C1/C8/C16 are client concurrency levels. Bench/prod shows one VRAM reading after the benchmark and one after the production-config smoke test. Coding scores exclude unanswered tasks.

- Speed falls with weight size, as expected: m470 leads at every concurrency (C1 108.6 vs 90.2 tok/s for m595). The C8/C16 aggregate is roughly flat across tiers (212–238 tok/s), so the quantisation choice buys single-stream latency, not batched throughput.
- BFCL gains 1 item going from m470 to m545 (38/40 to 39/40) and then holds at 39/40 for m595. HumanEval+ is 17/17 for all three, which is the whole answered set per tier — the scorer padded to 164 and only 17 items were answered inside the 10-minute QualityBench deadline, so HumanEval+ here is a weak discriminator, not a full-suite result.
- MBPP+ pass rates among answered items: 29/37 (78.4%) for m470, 31/36 (86.1%) for m545, 28/34 (82.4%) for m595. m545 is the best of the three on MBPP+ and ties m595 on BFCL, at 91.96 C1 tok/s versus 90.16.
- For each tier, `window.sh` copied its benchmark `config.yaml` unchanged to `config-prod-<tier>.yaml` before the next tier overwrote it.
- `window.sh` read `mem_info_vram_used` once per test after the workload. Actual peaks remain unknown. Samples ranged from 30.32–30.87 GiB after benchmarking and 30.32–30.34 GiB after smoke tests. The KV cache absorbs space freed by smaller weights (11.06 GiB for m470 versus 7.48 GiB for m595). The highest sample was m595 at 30.87 GiB after benchmarking versus 30.32 GiB after the smoke test.

### BetterBench with and without FileFlows (2026-12-30)

The follow-up used BetterBench quick with seed 42 and greedy decoding. Each concurrency level completed 48/48 requests per row. Throughput is aggregate tok/s. VRAM is the highest recorded sample across loading and inference. Short spikes between samples can be missed.

| Muse | Transcode | C1 | C8 | C16 | Sampled GiB |
| --- | --- | --- | --- | --- | --- |
| Uncensored m545 | No | 98.34 | 216.35 | 227.11 | 30.32 |
| Uncensored m545 | Yes | 90.16 | 207.27 | 216.96 | 30.32 |
| Uncensored m595 | No | 92.19 | 217.56 | 229.51 | 30.90 |
| Uncensored m595 | Yes | 80.49 | 197.45 | 199.16 | 30.32 |
| Censored m595 | No | 90.32 | 219.94 | 239.94 | 30.32 |
| Censored m595 | Yes | 84.72 | 203.54 | 207.62 | 30.32 |

Censored m595 dropped from 239.94 to 207.62 tok/s at C16 with transcoding (13.5%). The follow-up did not run QualityBench. Arm C scores apply only to the uncensored files.

Phase 2 of each arm deleted the pod and configmap, started the FileFlows VAAPI loop, and created a fresh pod beside it. FFmpeg was confirmed running during reload, all three arms became ready and answered, and 30/31/32 FFmpeg passes completed with 0 failures (m595/m545/censored m595). Long-context needles passed 3/3 at ~162K tokens both before and with transcoding. The production config restored and answered as qwen-4 and muse-1.5; the provisional 28.4 GiB ceiling was exceeded in samples (30.90 GiB on the m595 no-transcode benchmark, 30.32 GiB during reload and transcode), and the Muse fleet floor is lowered to 786432 tokens (three full sessions) so its computed two-model claim is ~28.1 GiB instead of 29.81. Reload under transcode is now verified at the measured 1M-floor footprint; the reduced floor's claim is calculated from the 2.14.0 startup report and needs production confirmation.

### Open before the merge decision

- Verify censored m595 quality and test Qwen Unbound v1.4 alongside transcoding. The m470 tier has no concurrent run.
- Confirm the 786432-token Muse fleet floor and 1,140,736-token Unbound Qwen floor in production; sampled VRAM exceeded the provisional 28.4 GiB ceiling before the Muse floor reduction.
- HumanEval+ and MBPP+ were scored manually. QualityBench's evalplus scoring container failed under the `docker`→podman shim (it only passes `--userns=keep-id --security-opt label=disable` when the CLI is literally `podman`, so the container could not read `/cache`). `rescore.sh` re-merged the shards, padded, and re-ran `evalplus.evaluate` under podman with the cache mounted, then recomputed k/n from `items.write`. The numbers above come from that path, not from QualityBench's own scorer.

### Staged for the matched window (2026-12-29 22:32 to 23:20 CET)

- Qwen Unbound v1.4 (`VND3200/Qwen4-35B-A3B-Unbound-v1.4-Radiance-IQR-V4-DFlash2@22c17aed`, `qwen4-35b-a3b-unbound-v14-iqr-v4-df2.rad`, 42,247,364,608 bytes, SHA-256 `a433c1fa…d5747`) is on the `ktq-r0717-qwen` PVC (48Gi, ceph-filesystem) at `/models`, with `control-vector.gguf` (`2f81416d…626e`) and `control-vector.json` beside it. The staging pod `ktq-qwen-stage` (curl image, `sleep 21600`) mounts it and expires on its own.
- The bench PVC `ktq-r0717-bench` (120Gi, 102 GiB used) holds the three **uncensored** KTQ v1 tiers (`af9a046c`: m470, m545, m595) and the r0.7.17 plugin tree under `plugins/`, plus the **censored** KTQ v2.3 m595 that PR #8444 pins (`ktquant/muse-glimmer-1.5-30b-ktq@e2166990`, `muse-glimmer-1.5-30b-ktq-v1-m595-dflash2.rad`, 28,646,641,664 bytes, SHA-256 `a074ffba…3270`, staged 22:34 and verified 23:30). Both m595 files are byte-distinct, so the censored-versus-uncensored comparison has both inputs on the card's PVC.
- The manifest's `flex.kv.min-tokens` values (Muse 786,432 after the 2026-12-31 review; qwen-4 1,140,736) have not been re-measured on 2.14.0 + r0.7.17 against the Unbound file; the 28.84 GiB figure in the qwen-4 comment comes from Radiance 2.9.0 at a 1.33M-token floor. The single-model window reports (Muse 20.59 GiB weights, 7.48 GiB KV, 29.81 GiB held) show the 1M floor was slightly above the 29.22 GiB earlier reload limit.

Worktrees: plan in `/home/tanguille/Documents/PriveProjecten/cluster` on `feat/klipper-grafana-dashboard-26285` (upstream deleted). Candidate in `/tmp/cluster-radiance-ktq` on `feat/radiance-ktq-m595`. Evidence in `.worktrees/radiance-214-evidence` on `docs/radiance-2.14-evidence` (#8501). Dashboard fix in `.worktrees/radiance-dashboard-url` on `fix/radiance-dashboard-url` (#8502).

## Radiance 2.14.0 prerequisite

- [#8492](https://github.com/Tanguille/cluster/pull/8492) pins Radiance 2.14.0. Its [ABI header](https://git.stilldeadco.de/radiance/radiance-ro/raw/tag/v2.14.0/abi/rad_abi.h) reports 54, and its loader rejects ABI 53 plugins. The [KTQ port](https://git.stilldeadco.de/ktquant/radiance-ktq/issues/682) shipped as [r0.7.15](https://git.stilldeadco.de/ktquant/radiance-ktq/releases/tag/ktq-2.14.0-r0.7.15) (ABI 54, published 2026-12-29 00:03 UTC; issue #682 closed). Gate the integrated candidate on the verified ABI 54 gfx1201 bundle. Check its checksum (done: `856f69b9bb2586a7ab8f495b9766d5f889da2f547b762e68d620e7e7eb6a8b2b`), exported layout fingerprint, kernel resolution and loading before opening the outage.
- The dashboard URL proposed by #8492 returned HTTP 404 (live `GrafanaDashboard radiance-engine` was `InvalidSpec`). The [upstream read-only mirror URL](https://git.stilldeadco.de/radiance/radiance-ro/raw/tag/v2.14.0/deploy/grafana/radiance.json) returned HTTP 200 with identical JSON (49 panels, all 43 queried metrics present on 2.14.0); fixed in PR #8502. Verify Grafana imports it after rollout. [#8365](https://github.com/Tanguille/cluster/pull/8365) also edits this file (2.13.0 URL) and is conflicting; rebase it after #8502.
- Use A (2.13.0 with current production weights), B (2.14.0 with those same weights and no external plugins), and C (2.14.0 with the final #8444 weights and ABI 54 bundle). A vs B measures the engine upgrade. B vs C measures the candidate change on the new engine. A vs C covers the rollout outcome. If an arm cannot fit, use separate windows and keep the settings and evidence comparable.
- Track the eight review findings through disk coexistence, startup time budget, persistent caching, Muse headroom, Qwen configuration documentation, plugin path precedence, required kernel inventory, and explicit draft settings. Resolve threads only after the final changes and evidence are available.

## Process Instructions

- After completing each step, update the plan with the current status.
- Pause for user confirmation before proceeding to next step.
- Suggest the prompt for continuing to the next step.
- After the last step, make a final documentation pass. Once the contents of the plan have been consolidated into existing documentation, the plan file can be removed. If there is no relevant existing documentation, the plan should be reworked into a reference document.

Every prompt must verify the branch and worktree before doing any work.

## 1. Preflight and freeze the comparison

Allow 30 minutes for preflight, up to 45 minutes per BetterBench arm and budget QualityBench from a timed quick run. Reserve 30 minutes exclusively for recovery. Schedule separate approved windows if the two models and all arms cannot fit. Never start an arm that crosses the recovery cutoff.

- Record the current production revision, active model and traffic, image digest, GPU/driver, model hashes, plugin archive hash and ABI, effective engine flags, and client versions. Baseline A is the currently serving config for each model. Candidate B is the proposed config for that same model. Keep their HTTP model aliases consistent within each lane and verify the loaded model from engine logs as well as the HTTP response.
- Verify that the existing window lock and independent recovery timer work and that the recovery path restores the captured production revision and passes real inference. Inspect the rehearsal scripts before reuse. Keep the prior image, plugins and model artifacts available for rollback.
- Measure control-1 disk and inode headroom with old and new artifacts coexisting, plugin extraction and prefix-cache growth included. Project below the node's documented 75% image GC threshold and abort on DiskPressure, eviction, or unexpected cache growth. No cache deletion during the window.
- Verify existing GPU clients and collect idle and representative transcode VRAM baselines. Confirm the slot and stop conditions before making any live changes.
- Resolve the bootstrap and configuration questions before freezing B: cold download with aggregate deadline inside the startup probe budget, verified cache hit and restart with upstream unreachable, interrupted or corrupt extraction recovery, resolved kernel paths for both models, and explicit Muse draft settings or documented engine defaults. Ensure the rehearsal exercises the same command, mounts and security context as the PR.

Continue prompt: “Confirm the preflight and authorize the isolated HTTP benchmark window.”

## 2. Run matched HTTP arms

- Use the existing isolated bench workload and loopback port-forward. Verify `GET /v1/models` and both streaming and nonstreaming `POST /v1/chat/completions`. Keep unrelated clients off the benchmark endpoint. Run one arm at a time with the existing lock and recovery marker.
- For each model, run the three arms above under matched prompts, seed where supported, reasoning and sampling settings, token budgets, shared context limit, concurrency, and cache policy. Use identical warmups and separate cold-start measurements. Log actual effective settings and decode band. Repeat affected speed arms if thermal state, GPU activity, caching, or the decode band differs materially.
- Run BetterBench at C1, C8 and C16 with identical workloads. Capture per-level request counts, errors, aggregate and per-stream throughput, time to first token, and raw results. Run the existing eight-session production-shape replay and check sustained latency and preemptions. Use local-llm-tuner only if a lightweight HTTP diagnostic adds value.
- Run QualityBench quick for both models on exactly the same item set per model. Keep item-level grades and identify timeouts, truncated outputs and broken tool calls separately. Compare paired outcomes by task, with special attention to BFCL. Use a larger matched suite for any ambiguous or material regression before making a merge decision.
- Exercise genuinely long prompts near the configured limits and record successful context, latency, and peak VRAM separately from the shared-limit comparison. Repeat candidate model reload and inference with a representative FileFlows/Jellyfin transcode active. Confirm both inference and transcode complete without stalls, failures or restarts.

Continue prompt: “Review the benchmark evidence and confirm whether to proceed with merge preparation.”

## 3. Restore production and decide

The recovery trap and watchdog apply throughout the window. Abort and recover immediately on production impact, OOM, eviction, blocked reload, unexpected artifact/kernel selection, failed health checks, or the recovery cutoff. Verify the restored production revision, ready endpoints, a real qwen-4 completion through the production route, and normal transcode operation. Clear the recovery marker only after verification.

Proposed acceptance gates, adapted from the December Qwen runbook:

- All BetterBench requests succeed. Matched throughput is at least 90% of baseline at C1 and C8 and 85% at C16. Eight-session throughput is at least 90%, median TTFT at most 1.25×, with zero errors and preemptions. Treat unmatched or contaminated runs as incomplete.
- Quick QualityBench completes the same items with no task losing three or more net passes and no BFCL loss. Escalate ambiguous or user-visible quality changes to a larger matched run. Keep paired grade changes and totals.
- Peak GPU memory stays inside the measured shared-GPU budget, with actual concurrent transcode and reload successful. Use 28.4 GiB as the prior runbook's provisional ceiling pending measurement. The earlier 29.23 GiB Muse smoke requires explicit resolution. Document any reduction in usable context before approval.
- Cold and cached startup both pass for Qwen and Muse. Startup, disk and rollback evidence is recorded. Resolve all actionable review threads and check CI on the final published head before taking the PR out of draft.

Save raw client results, timestamped server logs, GPU/disk observations and recovery evidence with the candidate identity. Consolidate the results in the local-models runbook before closing this plan.

Continue prompt: “Review the final evidence and authorize publication of the validated changes.”
