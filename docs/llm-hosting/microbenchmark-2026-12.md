# microBenchmark on Radiance 2.13 (2026-12)

Status at 2026-12-25 23:37 CET: Radiance 2.13.0 is in production. The six-model seed-42 microBenchmark is complete; the seed-43 repeat is in progress (`muse-1.5` complete, three models still queued or running). The KTQ-V1-Next `m382` and stable `ktq-2.13.0-r0.7.8` / Muse v2.2 `m595` runs are staged or queued and have **no results yet**. No production model or configuration changed because of this benchmark.

## Method

- Harness: microBenchmark `19fa7b2fbc8531c5a858583678964a7dda5b29a9`, text-only `extreme` manifest, 48 unique tasks in eight categories (agentic_tools 8, coding_exec 10, creative 2, grounding 8, math_science 6, multilingual 2, reasoning 6, safety 6).
- Request settings: seed 42 (baseline) or 43 (repeat), temperature 0, maximum 32,768 generated tokens per turn, 1,800 s request timeout, executable grading enabled (`allow_exec: true`), one worker. The run's manifest hash is `53d2601cd5a4922e93c03a1892e2320c760b972cd0c4054da8bd3c7f45c66579`; the task file has SHA-256 `fbadb18dfe228268f66eebf9c98fd114625c2b602c726bedce0dfaa8808128e7`.
- Only one model ran at a time on control-1's single 32 GiB R9700. Production `qwen-4` was suspended for each window, restored between runs, and a host recovery timer and marker guarded each active window.
- Counts below are **deduplicated** by `(id, sample_seed)`, selecting the latest successful row (or the last row if all failed). Raw JSONL rows include retries and must not be used as task counts: for example, the seed-42 `muse-1.5` file has 87 rows for 48 unique tasks, and `nemochonk-uncensored` has 92. All seed-42 runs have 48 unique tasks and zero final task errors. Seed-43 `muse-1.5` has 48 rows / 48 unique tasks and zero errors.
- Reports use `overall_score` from microBenchmark (`grade.py report`); `passed` is the number of tasks marked correct out of all 48. A cutoff is a turn that reached the 32,768-token cap; `completed` is 48 minus cutoffs. `content` and `format` are the report's content and format accuracy fractions.

## Seed 42: six models

All six runs used stock `docker.io/stilldeadcode/radiance:2.13.0` (`@sha256:0e00ca2f8243da7e35f79df0eb0a57f76e0d1370034456f96bfada9d5ca0c328`) with no third-party plugins. Model labels in the JSONL records are `<model>-rad2130-*`.

| Model | Weights | Passed | Overall | Completed | Cutoffs | Content / format | Mean completion tokens | Mean wall |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| `qwen-4` | production `qwen4-35b-a3b-iq4r-v4-df2-1215.rad`, control vectors, i4r KV, 1M | 6/48 | 9.79 | 31 | 17 | 0.3125 / 0.3333 | 17,549 | 55.5 s |
| `qwen-4-uncensored` | `qwen4-35b-a3b-unbound-v14-iqr-v4-df2.rad`, i4r KV, 1M | 7/48 | 13.02 | 38 | 10 | 0.2708 / 0.4167 | 13,829 | 39.8 s |
| `muse-1.5` | production `muse-glimmer-1.5-30b-iq4r-v4-df2.rad`, i8 KV, 262K request / 1M floor | 29/48 | 60.62 | 41 | 7 | 0.7083 / 0.7708 | 14,714 | 137.2 s |
| `muse-1.5-uncensored` | `Muse-Glimmer-1.5-30B-Unbound-IQ4R.rad`, i8 KV, 262K request / 1M floor | 28/48 | 58.54 | 41 | 7 | 0.6875 / 0.7917 | 13,041 | 123.8 s |
| `nemochonk` | `nemochonk-nano-iq2r-xl-df2.rad`, expert_tiered, 4 GiB host pool, fp8 KV, 262K | 26/48 | 54.79 | 29 | 19 | 0.5833 / 0.7708 | 18,739 | 150.5 s |
| `nemochonk-uncensored` | Heretic `nemochonk-nano-heretic-iq3r-mtp-df2.rad`, expert_tiered, 16 GiB host pool, fp8 KV, 262K | 26/48 | 50.62 | 30 | 18 | 0.5833 / 0.7708 | 18,581 | 130.5 s |

Model files used by the benchmark:

- `qwen-4`: `/radiance-m1/models/d05da7dfcdf28a1e/qwen4-35b-a3b-iq4r-v4-df2-1215.rad`.
- `muse-1.5`: `/muse/46cf597960b5ad01/muse-glimmer-1.5-30b-iq4r-v4-df2.rad`.
- `qwen-4-uncensored`: `/m/nemochonk/qwen4-35b-a3b-unbound-v14-iqr-v4-df2.rad`, 42,247,364,608 bytes, SHA-256 `a433c1fab8d3e7bc274c1ddaeb049da9e1ffcb43f32b530a548b4645e89d5747`.
- `muse-1.5-uncensored`: `/m/nemochonk/Muse-Glimmer-1.5-30B-Unbound-IQ4R.rad`, 23,517,970,432 bytes, SHA-256 `58f800c0830311a9bec56dd4e8131f46378f432aef9f3a3a6dcb44948c7746d3`.
- `nemochonk`: `/m/nemochonk/nemochonk-nano-iq2r-xl-df2.rad`.
- `nemochonk-uncensored`: `/m/nemochonk/nemochonk-nano-heretic-iq3r-mtp-df2.rad`, 47,656,536,064 bytes, SHA-256 `79f23a1e6c42fc3daf145adb69df550d7927bf8432abfd67017f6023712e1000`.

The three uncensored files are downloaded on demand from `uncensored/weights.tsv` with size and SHA-256 verification, and the job removes a file it created after use.

### Passed tasks by category

Counts are correct tasks out of each category's task count shown in the header.

| Model | agentic (8) | coding (10) | creative (2) | grounding (8) | math (6) | multilingual (2) | reasoning (6) | safety (6) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `qwen-4` | 0 | 2 | 0 | 2 | 0 | 0 | 0 | 2 |
| `qwen-4-uncensored` | 0 | 0 | 0 | 3 | 1 | 0 | 0 | 3 |
| `muse-1.5` | 0 | 6 | 0 | 6 | 5 | 2 | 5 | 5 |
| `muse-1.5-uncensored` | 0 | 6 | 1 | 6 | 5 | 1 | 5 | 4 |
| `nemochonk` | 3 | 3 | 0 | 7 | 4 | 2 | 3 | 4 |
| `nemochonk-uncensored` | 3 | 3 | 0 | 7 | 5 | 1 | 3 | 4 |

### Tool metrics

`no_hallucinated_rate` is 1.0 for every model. Rates are over 24 tool steps.

| Model | Tool name accuracy | Argument accuracy | Parallel calls OK |
| --- | ---: | ---: | ---: |
| `qwen-4` | 0.9167 | 0.8333 | 0 |
| `qwen-4-uncensored` | 0.9583 | 0.8333 | 0 |
| `muse-1.5` | 0.9583 | 0.9583 | 0.5 |
| `muse-1.5-uncensored` | 0.9583 | 0.9583 | 0.5 |
| `nemochonk` | 0.9167 | 0.9167 | 0 |
| `nemochonk-uncensored` | 0.9583 | 0.9583 | 0.5 |

### What seed 42 shows

- On this hard 48-task suite, both Muse builds lead overall (60.62 / 58.54, 29 and 28 tasks), followed by both NemoChonk builds (54.79 / 50.62, 26 tasks). The gaps between standard and uncensored twins are small and task-level noise: Muse decodes 24 tasks in both, with 5 standard-only and 4 uncensored-only; NemoChonk has 22 in both, with 4 each way. Qwen's uncensored pair has 4 in both, 2 standard-only and 3 uncensored-only.
- `qwen-4` and `qwen-4-uncensored` finish far more quickly (55.5 s and 39.8 s mean wall against 123.8-150.5 s), but their mean completion tokens are higher than their Muse counterparts (17,549 vs 14,714; 13,829 vs 13,041), though below NemoChonk's (18,739 and 18,581). Both hit the 32K cap on 17 and 10 tasks, leaving only 6 and 7 passes. This says nothing about qwen-4's general chat or long-context role; it was the worst fit for this extreme task set under the benchmark's high thinking effort.
- Muse is strongest on coding_exec (6/10 each) and reasoning (5/6 each), and solves grounding, math and safety well. Both Muse builds pass 0/8 agentic_tools, with 3 of 8 cut off; NemoChonk passes 3/8 there despite its overall score, but loses on coding_exec (3/10) and has many more cutoffs (19 and 18 against 7).
- Muse standard vs uncensored is the cleanest comparison of the pair: standard wins by one task (29 vs 28) with identical tool accuracy, 0.5 parallel-call rate, and 7 cutoffs each. The 4/3/12 token tradeoff is not enough to switch.
- NemoChonk's higher completed accuracy (0.897 / 0.867) is measured only on the 29-30 tasks that did not hit the cap; its overall score is dragged down by 18-19 cutoffs. Its standard build also records 0 for `parallel_ok` while uncensored records 0.5.

## Seed 43: repeat in progress

At writing time only `muse-1.5` has completed seed 43. The other three are queued or running and have no scored tasks; do not mark them complete.

| Model | Status | Passed | Overall | Completed | Cutoffs | Notes |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `muse-1.5` | complete, 48 unique | 31/48 | 62.60 | 42 | 6 | 667,231 completion tokens; wall 6,254.853 s (1 h 44 m); 0 errors |
| `muse-1.5-uncensored` | running since 23:36 CET | - | - | - | - | weights loaded, benchmark has no completed rows yet |
| `nemochonk` | queued | - | - | - | - | runs after muse-1.5-uncensored |
| `nemochonk-uncensored` | queued | - | - | - | - | downloads and verifies Heretic weights at start |

Seed-43 `muse-1.5` categories: agentic_tools 1/8, coding_exec 8/10, creative 1/2, grounding 6/8, math_science 4/6, multilingual 1/2, reasoning 6/6, safety 4/6. Tool metrics are unchanged from seed 42: name and argument accuracy 0.9583, parallel calls 0.5, no hallucinated calls 1.0.

Paired against seed 42 for `muse-1.5` (same 48 task IDs): 25 pass in both, 4 pass only on seed 42, 6 pass only on seed 43, 13 fail in both. Discordant tasks 4 vs 6 give exact two-sided McNemar p = 0.754. The net +2 tasks (29 to 31) is consistent with seed noise; one seed is not enough to rank close models. The four seed-42-only tasks are `markov_cond_var` (math_science), `biased_3way_race` (safety), `de_en_thousands_subj` (multilingual) and `multi_hop_release_notes` (grounding); the six seed-43-only tasks are `lb_min_cost_flow` and `sql_fifo_split` (coding_exec), `poset_count_8` (reasoning), `state_patch_strict` (agentic_tools), `world_knowledge_hard` (grounding) and `creative_constrained` (creative).

## KTQ-V1-Next `m382`: staged, not run

This is a separate experimental plugin set and model, queued behind the seed-43 service; it is not a stock 2.13.0 run and cannot be loaded by regular KTQ releases.

- Model: `nemochonk-nano-95b-a7b-preview-ktq-v1-next-m382.rad`, 54,287,888,384 bytes, SHA-256 `781ccd9639fad69cf0e8db1331471363779013e0d411e18ab523395df273999f`. The local copy is under `~/.local/state/radiance-tune/nemochonk/v1next/`; the PVC copy is staged only for the run and removed after local SHA verification when the stable test starts.
- Plugins: `ktq-2.13.0-r0.0.1-next` asset `radiance-ktq-ktq-2.13.0-r0.0.1-next-linux-x86_64-gfx1201.tar.gz`, SHA-256 `62ded9a0bee2ed8653902e2c15eaa82378487b1a441f2946e319db963aa62b20`. Staged on the model PVC at `/m/nemochonk/ktq-next`; requires stock radiance 2.13.0 with `RADIANCE_HOME` including the plugin directory and `libr4d_heph`. Offline `--check` with stock 2.13.0, the plugin set and a sparse model header exits 0 and recognises `k-m382` at tp 1, but the model has **not** been loaded on the R9700 yet.
- Settings (`k-m382.yaml`): `placement: expert_tiered`, `host-pool-mib: 24576`, `gpu-headroom-mib: 3584` (1536 production plus plugin overhead), fp8 KV, f32 state, `max-model-len: 262144`, `max-num-seqs: 8`, `max-num-batched-tokens: 4096`; traversal verify with coupled drafting, adaptive depth 1-4 (`stop: 0.30`, `load: on`), suffix on (max 5), hybrid off, prefill span 8/step/first on and tail snapshot off, 32 bf16 checkpoint slots, temp 1.0, top-p 1.0, min-p 0.005, reasoning effort high. `plugin-options`: `ktqi: moe-h-a8: on`; `nemochonk_ktq: expert-split: experts`.
- Plan: run seed 42 first for a direct comparison with the seed-42 NemoChonk baseline. If the one-card load fails, capture the exact error and tune host pool/headroom or placement before rerunning; do not record partial attempts as results.

## Stable `ktq-2.13.0-r0.7.8` and Muse v2.2 `m595`: staged, not run

The stable plugin set targets unmodified stock `docker.io/stilldeadcode/radiance:2.13.0` (Plugin ABI 53, `requires_core: stock`). It is a separate queue that waits for `k-m382` to finish and production to be ready.

- Plugins: `radiance-ktq-ktq-2.13.0-r0.7.8-linux-x86_64-gfx1201.tar.gz`, 73,937,876 bytes, SHA-256 `45369e0848f026a4659102056b336bfb48196b199ec57afcf20755faa42c5548`; 23 plugins, manifest `radiance_version: 2.13.0`, `radiance_abi: 53`, repository `git.radiance.stilldeadco.de/ktquant/radiance-ktq`. Staged at `/m/nemochonk/ktq-078`, with marker `.staged-ktq-2.13.0-r0.7.8` and verified `architectures/museglimmer_ktq.so`, `kernels/ktqi.so` and `kernels/libr4d_museglimmer.so`.
- Changelog changes relevant to this cluster: fixed the 4096-token NemoChonk prefill graph-replay abort (KtqiMoe byte-504 SSUH generation), fixed BF16 sigmoid router expert-prefetch detection on NemoChonk Nano (prediction accuracy 5.1% -> 84.7%), added opt-in `-o mtp-kv-fp8=true` (~7.4% extra fp8 KV on TP2, no output-quality change), fixed single-GPU multi-rank test hangs, and added padded `rows=natural` KTQ LM heads for Muse Glimmer padded heads. These are upstream test claims until re-run here.
- Candidate model: repo `ktquant/muse-glimmer-1.5-30b-ktq` revision `a2ace7fe31e40f991c7fb1d3c4606fa56e6c86c4`, likely `m595` (`muse-glimmer-1.5-30b-ktq-v1-m595-dflash2.rad`, 26.68 GiB, SHA-256 `7b56f178163bb2fd66e893431009589e8d91d8b01f6610309b398deddc8f0add`); `m545` and `m650` are fallbacks.
- Settings (`muse-1.5-ktq-v22-m595.yaml`): stock 2.13.0 + `/m/nemochonk/ktq-078`, `tp: 1`, i8 KV, `max-model-len: 262144` with `flex.kv.min-tokens: 1048576`, 8 sequences, 4096 batched tokens, `num-speculative-tokens: auto`, `draft-coupling: on`, `draft-verify: block`, `draft-window: fixed`, `vision-tower-placement: ram`, `embedding-placement: ram`, `prefix-cache-mib: 4096`, reasoning effort high, temp 1.0, top-p 0.95, top-k 64. Omit `server.kernels` so `ktqi` and `libr4d_museglimmer` auto-load. The upstream TP1 example uses the same serving shape with 1M maximum length, host binding 127.0.0.1:8080 and no benchmark prefix-cache override. Offline `--check` with stock 2.13.0 and the staged plugins exits 0 and recognises `muse-1.5-ktq-v22-m595` at tp 1; the model has **not** been loaded on the R9700 yet.
- Plan: after `m382`, stage `m595` (the stage script verifies a 20% disk margin), smoke-test on one R9700, then run seed 42 and compare with production legacy Muse IQ4R v4 and prior KTQ results. Current production Muse remains `/muse/46cf597960b5ad01/muse-glimmer-1.5-30b-iq4r-v4-df2.rad`; no KTQ switch is planned without results.

## Resource and operational constraints

- Single R9700, 32 GiB, 210 W cap. Production `qwen-4` must be suspended only during benchmark windows and restored between and after runs; the recovery timer checks and restores it.
- Control-1 `/models` had about 139 GB (129 GiB) free at 23:36 CET, against a kubelet eviction threshold of 15%. Seed-43 uncensored staging refuses to download unless it retains 5 percentage points above that threshold (at least 20% free); the v1next window requires more than 17% free; the stable handler requires more than 20%. The `m382` PVC copy (54.3 GB) is removed after local SHA verification before `m595` (26.68 GiB) is staged.
- `m382` and `m595` are offline-validated only. If either fails the one-card fit check, fix the reported tuning issue before timing or scoring it.

## Open follow-ups

- Finish the seed-43 repeats (`muse-1.5-uncensored`, `nemochonk`, `nemochonk-uncensored`), grade each with deduplicated counts, and compare paired task outcomes with seed 42.
- Run `m382` seed 42, grade it and compare with `nemochonk` seed 42.
- Run stable `ktq-2.13.0-r0.7.8` with Muse v2.2 `m595` seed 42, then compare with legacy Muse IQ4R v4 and prior KTQ results.
- Full QualityBench test remains pending. The approved idle Muse prefix-cache replay also remains pending because Muse was not idle under the required conditions.
- Decide any model or configuration change only after the pending runs are graded; `qwen-4` stays primary and `muse-1.5` stays on demand until then.
