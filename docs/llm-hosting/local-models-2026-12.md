# Local models on one R9700 (2026-12)

One radiance process on control-1's R9700 (gfx1201, 32 GB, 210 W cap) serves two models, one at a time: `qwen-4` (Qwen4-35B-A3B, the primary model since 2026-12-04, also `qwen-4-auto` and the `default` alias) and `muse-1.5` (Muse Glimmer 1.5 30B), which replaced `inkling-2-mini` in December 2026. Mistral 5 Nano (95B-A7B, released as NemoChonk-Nano) was tested beside them and is [not served](#mistral-5-nano-not-served). Inkling's records are in git at `f2b18ef04c` (`docs/llm-hosting/inkling2-mini-2026-11.md`).

| Use | Model | Why |
| --- | --- | --- |
| Agents, chat, anything with more than one user | `qwen-4` | Twice Muse's speed for one request, 2.6 times at 8 (Muse's cap), and 1M context |
| Hard coding and single questions where quality matters more | `muse-1.5` | Best scores of all models tested here, and it fits the card |

## Scores

### How to read the scores

- **microBenchmark.** Higher is better on the fixed 48-task `extreme` suite (seed 42, overall 0–100). Format accuracy measures response format. Use paired McNemar tests for single-seed differences. Muse m595 gains were inconclusive (rounded p ≥ 0.18).
- **BetterBench quick.** C1/C8/C16 show aggregate tok/s at 1/8/16 concurrent requests (48 requests per level, seed 42, greedy). Higher is faster. C1 per-request decode measures single-user speed. Lower median time to first token (TTFT p50, ms) is better.
- **QualityBench quick.** BFCL measures tool calling (correct out of 40), IFEval instruction following (out of 55). Higher is better. A deadline cut means only replies reached before the cutoff could be scored.
- **Arm C HumanEval+ and MBPP+ (evalplus).** Compare pass rates k/n among answers received within 10 minutes. HumanEval+ has 164 tasks. MBPP+ denominators vary by tier (37/36/34).
- **VRAM.** Weights and KV pool are the static weights and cache shares in the startup budget. Arm C sampled `/sys/class/drm/card*/device/mem_info_vram_used` once after each test. `gpu-headroom-mib: 1536` reserves space for Jellyfin/FileFlows transcoding.

| microBenchmark field | Meaning | NemoChonk, seed 42 |
| --- | --- | --- |
| `completed_n` / `n` | Finished within the deadline / all tasks | 29/48 |
| `cutoffs` | Tasks cut short | 19 |
| `accuracy` | Passed / all 48 tasks | 26/48 |
| `completed_accuracy` | Passed / completed | 26/29 (89.66%) |

The same 26 passes count in both accuracy measures. Only the denominator changes.

### December model comparisons

BetterBench, 20 passes a category, temperature 0.7, measured 2026-12-18 to 2026-12-20 on the same card, each model alone in the process. Aggregate tok/s at 1 to 16 concurrent requests.

| | qwen-4 | Muse, freqmodn 4-bit | Muse, keptn 5.0 bpw | Muse, keptn uncensored | Muse, 4-bit from Meta's INT4 | Muse, 5-bit | Mistral, 3-bit experts | Mistral, 4-bit experts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Single stream, combined tok/s | 192.1 | 96.7 | 90.6 | 93.7 | 105.8 | 93.9 | 64.9 | 40.5 |
| 1 / 2 / 4 concurrent | 120 / 203 / 320 | 87 / 138 / 179 | 85 / 139 / 208 | 85 / 137 / 215 | 94 / 163 / 220 | 85 / 146 / 194 | 57 / 91 / 125 | 34 / 36 / 36 |
| 8 / 16 concurrent | 611 / 744 | 237 / 289 | 263 / 321 | 272 / 325 | 278 / 344 | 252 / 319 | 142 / 147 | 33 / 29 |
| Prefill at 16K / 64K, tok/s | 7,609 / 7,712 | 2,211 / 2,023 | 1,351 / 1,281 | 1,339 / 1,269 | 2,029 / 1,872 | 1,992 / 1,843 | 2,032 / 3,034 | 913 / 930 |
| TTFT p50, ms | 44 | 211 | 302 | 296 | 165 | 171 | 243 | 1,144 |
| radiance | 2.9.0 | 2.11.0 + #1433 | 2.11.0 + #1433 | 2.11.0 + #1433 | 2.11.0 + #1433 | 2.10.1 | 2.10.1, patched | 2.10.1 |

Concurrent rows show total tok/s across requests. TTFT measures the wait before output starts.

qwen-4's single stream moved between 148 and 241 tok/s over a week of runs with different draft settings and the card in its fast or slow band; the column is the run the other models were compared with (draft depth 3).

QualityBench quick, 400 questions, thinking on at effort high, 131K thinking cap. GSM8K is recounted by hand: the grader misreads answers written in LaTeX.

| | qwen-4, two runs | Muse, freqmodn 4-bit | Muse, keptn 5.0 bpw | Muse, keptn uncensored | Muse, 5-bit | Mistral, 3-bit experts |
| --- | --- | --- | --- | --- | --- | --- |
| Total of 400 | 350, 352 | 365 | 365 | 366 | 361 | 356 |
| GSM8K (132) | 131, 131 | 131 | 131 | 130 | 131 | 130 |
| IFEval (55) | 47, 48 | 51 | 52 | 53 | 52 | 50 |
| MMLU-Pro (100) | 81, 80 | 81 | 80 | 81 | 80 | 82 |
| HumanEval+ / MBPP+ (17 / 38) | 17 / 26, 17 / 28 | 17 / 30 | 17 / 30 | 17 / 30 | 17 / 30 | 16 / 29 |
| BFCL tool use (40) | 36, 36 | 38 | 38 | 38 | 36 | 34 |
| LiveCodeBench v6 (18) | 12, 12 | 17 | 17 | 17 | 15 | 15 |

Counts are correct answers. Commas separate the two qwen-4 runs.

Mistral with 4-bit experts finished only BFCL, with 36 of 40: at its speed beside the other models the quick tier takes about 12 hours.

- Paired on the same questions, Muse (freqmodn) beats both qwen-4 runs: 24 won and 9 lost (p 0.014), 20 and 7 (p 0.019). The Muse versions do not differ from each other (p 0.3 to 1), nor does Mistral from qwen-4 (p 0.4 to 0.6).
- The quick tier is close to its ceiling for these models: 317 of the 400 questions are right in all seven runs. Two qwen-4 runs alone differ on 22.
- Full LiveCodeBench v6 separates them better: Muse 5-bit solved 129 of 143, qwen-4's three full runs 87, 94 and 89 of the same. On the 102 questions both Muse builds answered, 5-bit solved 91 and the INT4 build 89, qwen-4 66 and 67.

### microBenchmark (Radiance 2.13, 2026-12)

The 48-task text-only `extreme` microBenchmark, six models, the seed-43 repeat and the KTQ candidates are in [microbenchmark-2026-12.md](microbenchmark-2026-12.md). Both Muse builds led the six-model comparison on seed 42.

| Model | Overall | Passed / 48 | Completed / 48 | Cutoffs | Passed / completed |
| --- | --- | --- | --- | --- | --- |
| `muse-1.5` | 60.62 | 29/48 | 41/48 | 7 | 29/41 |
| `muse-1.5-uncensored` | 58.54 | 28/48 | 41/48 | 7 | 28/41 |
| `nemochonk` | 54.79 | 26/48 | 29/48 | 19 | 26/29 |
| `nemochonk-uncensored` | 50.62 | 26/48 | 30/48 | 18 | 26/30 |
| `qwen-4` | 9.79 | 6/48 | 31/48 | 17 | 6/31 |
| `qwen-4-uncensored` | 13.02 | 7/48 | 38/48 | 10 | 7/38 |

Overall is the suite score out of 100. Only the last column excludes cutoffs. The two Qwen builds hit the 32K cap 17 and 10 times respectively.

The KTQ-V1-Next `m382` matched NemoChonk's 26/48 (overall 52.5), and the stable `r0.7.8` Muse `m595` scored 34/48 (overall 63.65), but its paired gain over legacy Muse (seed 42 29/48, seed 43 31/48) is not statistically significant (p 0.18 and 0.51) and `agentic_tools` stayed at 1/8. That suite did not change production: qwen-4 stays primary and `muse-1.5` stays on demand.

## Swapping

- The two do not fit on the card together. A request for one that is not loaded takes the card once the current one has served its quantum (5-30 s) and drained (30 s; open streams are then cut). Under mixed traffic they swap back and forth, so keep automated clients on `qwen-4` — or on the `resident` pool, a `pool: [qwen-4, muse15-30b]` virtual id in `radiance.yaml` that rides whichever member is resident and only loads the first when none is. Kritika's fallback uses it: a pinned `qwen-4-auto` fallback unloaded Muse on every omniroute failure (23 swaps in 2h, 2027-01-01). The pool answers with the resident model's default effort; it has no effort callout.
- Measured on 2026-12-20 on `ghcr.io/tanguille/radiance:2.11.0-muse15`, `muse-1.5` and `qwen-4` in turn: the first answer after a swap takes 18-19 s for qwen-4 and 21-26 s for Muse.
- The leaving model unloads (`park: unload`) and saves its prefix cache, so the pod pins one model's host memory at a time.
- Host memory decides whether a model loads: the engine keeps 8 GiB of the node free (`host-floor-mib`), so on control-1 a model can pin about 24.5 GiB. One that does not fit answers with HTTP 500 until memory frees up. qwen-4 sat exactly on that line with a 16 GiB prefix cache tier and failed for minutes after several restarts on 2026-12-20; the tier is 12 GiB since (22.0 GiB pinned). Muse pinned 27.5 GiB with that tier and left the node 6 GiB, so it has 4 GiB (19.5 GiB pinned, 14 GiB left free).
- Equal priority, no `ttl`. `warm-up: false`: nothing loads at start, and the first request waits for its load (up to `load-timeout`, 120 s).
- llmkube stages a new or changed file before it rolls the pod (`prefetch`), so a model change costs a restart and not a download.
- Disk on control-1: the two files take 70 GB and the prefix cache up to 27 GB per full tier. The kubelet drops images at 75% and evicts pods at 85% of the disk. A Model source change writes a new cache directory and leaves the old one behind; after the roll, remove the superseded directories (llmkube `cache clear` or by hand) and check free space before the next prefetch Job.

## Engine image

`docker.io/stilldeadcode/radiance`, 2.12.0 or later: the first release with [#1433](https://codeberg.org/StillDeadcode/radiance/pulls/1433), Muse 1.5's chat channels and tool-call parser, its own chat template, and KV splitting in its attention kernel. To roll back, use `ghcr.io/tanguille/radiance:2.11.0-muse15` (2.11.0 plus #1433), not stock 2.11.0: that leaks channel headers into Muse replies with several tool calls (16 of 16) and cannot compile the template in the Muse file.

2.12.0 always admits the waiting request with the least prefill left after its prefix-cache hit first; 2.11.0 took them in order of arrival.

Two defaults moved in 2.12.0 (`core/config.cpp`), and we keep both:

- `--draft-hybrid` is now on, so qwen-4 also verifies prompt-lookup drafts beside its DFlash2 head; muse-1.5 already set it. The output is the same, only the speed changes, and the `prodshape` gate measures it.
- `--prefill-interleave` serves `auto:0.25` instead of `auto:1`: decode-only steps wait a quarter of a chunk step's time, not all of it. muse-1.5 on stock 2.12.0 with it ran level with 2.11.0 plus #1433 at 1 and 16 in parallel and about 4% faster at 2 to 8, with prefill within 1% (BetterBench, 2026-12-22).

After an image bump, from `docs/llm-hosting`: `python3 bench/qualitygate.py needle --model qwen-4`, the `tools` and `vision` modes for both models, then `bench/prodshape.py --levels 8` with 0 preemptions. The card holds one model, so a bench means stopping production.

The engine takes only `--config`: llmkube renders it from `spec.radianceConfig` in `kubernetes/apps/ai/llmkube/models/radiance.yaml`, with each key's reason beside it. A change rolls the pod through `rolloutPolicy`.

### 2.13.0 to 2.14.0 A/B (2026-12-28)

Same weights (`muse-1.5`, `qwen-4`) and production config, on a standalone pod: each engine against BetterBench quick (`--seed 42 --greedy --decode --concurrency`) and QualityBench quick (IFEval, BFCL; thinking on, 32K cap), 2.13.0 (`sha256:0e00ca2f...a0c328`) against 2.14.0 (`sha256:4ffffc0f...f571b2`).

| | BetterBench 1 / 8 / 16 | QualityBench quick | held on card | settled free | load |
| --- | --- | --- | --- | --- | --- |
| `muse-1.5` 2.13.0 | 90 / 165 / 192 | BFCL 38/40 | 24.73 GiB | 5.6–5.8 GiB | 20.7–24.3 s |
| `muse-1.5` 2.14.0 | 92 / 183 / 196 | BFCL 38/40 | 24.39 GiB | 7.2–7.4 GiB | 19.4–19.7 s |
| `qwen-4` 2.13.0 | 244 / 659 / 807 | IFEval 46/55, BFCL 36/40 | 28.37 GiB | 2.2–3.0 GiB | 22.8–24.5 s |
| `qwen-4` 2.14.0 | 253 / 658 / 846 | IFEval 45/55, BFCL 35/40 | 28.37 GiB | 3.3 GiB | 22.3–23.9 s |

BetterBench reports aggregate tok/s. Held and settled free memory describe the loaded model, not peak usage.

- All 48 requests per level succeeded on both arms. Muse IFEval was cut by the 16-minute deadline on both arms.
- Quality moved by one item on each of qwen-4's tasks, inside the confidence interval; 2.14.0 also hit the 32K cap on 2 of 55 IFEval replies against 1 of 55, so the score understates it slightly. Muse is unchanged.
- 2.14.0's Muse allocates 17.20 GiB against 17.54 GiB and settles with about 1.6 GiB more free; qwen-4's claim is unchanged and it also settles about 0.3 GiB freer. Speed is up at the low and high ends (Muse +11% at 8, qwen-4 +5% at 16) and level in the middle.
- All 43 metrics the 2.14.0 Grafana dashboard queries are present in a 2.14.0 scrape; the `vllm:` compatibility names remain.

### KTQ Muse tier sweep on Radiance 2.14.0 (2026-12-29)

**PR #8444 remains a proposal. Production still serves stock weights.** Arm C tested [uncensored ktquant Muse](https://huggingface.co/ktquant/muse-glimmer-1.5-30b-uncensored-ktq/tree/af9a046c4de970f2e9f1fa93ddf33199377bc691) (`af9a046c`) with KTQ r0.7.17. The [censored v2.3 m595](https://huggingface.co/ktquant/muse-glimmer-1.5-30b-ktq/tree/e2166990a64c2cd77a291304dcf4b59078b74210) that PR #8444 pins (`e2166990`) was tested separately in [BetterBench with and without FileFlows](../plans/2026-12-28-radiance-ktq-http-session.md#betterbench-with-and-without-fileflows-2026-12-30). The table below covers only the uncensored sweep.

Each tier used its production model settings. The runner copied each `config.yaml` unchanged to `config-prod-<tier>.yaml`: `kv-cache-dtype: i8`, `max-model-len: 262144`, `flex.kv.min-tokens: 1048576`, `max-num-seqs: 8`, 4096 MiB prefix cache and speculation on. As in the earlier sweep, each tier served one model per process, so the engine gave the whole elastic share to the KV pool and did not apply the fleet `flex.kv.min-tokens` floor. The 2.14.0 startup report measures 20.59 GiB static weights and a 7.48 GiB KV pool (1,093,600 tokens) for m595, holding 29.81 GiB. PR #8444 lowers the two-model fleet floor to 786432 tokens (three full sessions, ~28.1 GiB computed claim); the single-model window is unchanged by that fleet-only setting.

| Tier | weights VRAM | KV pool | C1 agg tok/s | C8 | C16 | C1 median decode tok/s | BFCL | HumanEval+ | MBPP+ | Sampled VRAM bench/prod |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| m470 | 16.91 GiB | 11.06 GiB | 108.64 | 238.44 | 224.93 | 132.75 | 38/40 | 17/17 | 29/37 | 30.35 / 30.34 GiB |
| m545 | 19.17 GiB | 8.91 GiB | 91.96 | 212.27 | 216.10 | 115.58 | 39/40 | 17/17 | 31/36 | 30.32 / 30.32 GiB |
| m595 | 20.59 GiB | 7.48 GiB | 90.16 | 219.08 | 215.90 | 111.27 | 39/40 | 17/17 | 28/34 | 30.87 / 30.32 GiB |

C8 and C16 are aggregate tok/s. Bench/prod shows readings after the benchmark and after the production-config smoke test, respectively. Actual peaks are unknown.

- **Speed.** Single-stream decode slows as weights grow. m470 gives the lowest time per decoded token. Batched throughput stays roughly flat at 212–238 tok/s across C8 and C16.
- **Quality.** m545 leads MBPP+ (31/36) and ties m595 on BFCL. All tiers passed the 17 HumanEval+ tasks answered in 10 minutes. That small sample cannot distinguish them or establish a full-suite pass.
- **Scoring.** QualityBench's evalplus container failed under the Docker-to-Podman shim. Both coding suites were rescored manually with `rescore.sh` and Podman `--userns=keep-id`, excluding padding.
- **Memory.** The KV pool takes the space freed by smaller weights. The highest reading was 30.87 GiB after the m595 benchmark. Smoke test readings clustered at 30.32–30.34 GiB.
- **Reload beside transcoding (2026-12-30/31).** The matched follow-up reloaded each Muse arm with a FileFlows VAAPI FFmpeg loop active (one encoder confirmed during reload). All three reloaded and answered; 30/31/32 transcode passes completed with 0 failures (m595/m545/censored m595), and needles passed 3/3 at ~162K tokens both with and without the transcode. Reload and transcode samples peaked at 30.32 GiB, above the provisional 28.4 GiB ceiling; the lower 786432-token fleet floor keeps the expected fleet claim near 28.1 GiB.

**Open before rollout.** Censored m595 quality comparison against the uncensored tiers continues. Test Qwen Unbound v1.4 with transcoding before rollout. Confirm the reduced 786432-token Muse fleet floor in production.

## muse-1.5

### Proposed in PR #8444

- See the [uncensored tier sweep](#ktq-muse-tier-sweep-on-radiance-2140-2026-12-29) above.
- Pinned censored candidate: [KTQ v2.3 m595](https://huggingface.co/ktquant/muse-glimmer-1.5-30b-ktq) at `e2166990a64c2cd77a291304dcf4b59078b74210`, 28.6 GB. This file differs from the v2.2 benchmark winner. It passed BetterBench quick (seed 42) at C1/C8/C16 of 90.32 / 219.94 / 239.94 tok/s without transcode and 84.72 / 203.54 / 207.62 tok/s with FileFlows transcoding, peaking at 30.32 GiB sampled VRAM. During concurrent transcoding it reloaded with one FFmpeg encoder active and answered, completed 32 transcode passes with 0 failures, and passed long-context needles 3/3 at ~162K tokens both with and without transcode. Quality comparison against the uncensored tiers and the reduced 786432-token fleet-floor confirmation remain pending.

### 1M-context window (2027-01-01)

- Isolated window on the rebuilt m595 (`10050d9`, Radiance 2.14.0 `4ffffc0f…571b2`, KTQ r0.7.17), `max-model-len: 1048576`, `flex.kv.min-tokens: 1048576`, kv i8, 8 seqs, 4096 MiB prefix cache, 1536 MiB headroom: 20.59 GiB static weights, 7.35 GiB KV pool (1,072,656 tokens, 1.1 full-length sessions). Needles passed 3/3 at 10/50/90% depth, 1,029,811 prompt tokens each, ~450 tok/s prefill (~38 min each), VRAM peak 30.35 GiB, no transcode. With a FileFlows transcode running, 1/1 needle passed at 50% (445.8 tok/s, same 30.35 GiB peak), but the transcode loop's 6th pass hit its 110 s timeout mid-prefill after 5 clean passes. Production moved to KTQ r0.7.18 later on 2027-01-01 with the same `10050d9` file; this window was not repeated on r0.7.18.
- Shipped on the owner's call despite the failed transcode gate: `muse15-30b` now runs `max-model-len: 1048576` with the one-session `min-tokens: 1048576` floor in `kubernetes/apps/ai/llmkube/models/radiance.yaml`, trading three 262K sessions for one 1M session. The 4096 MiB prefix cache was left as tested (it holds 635,344 tokens, less than one 1M conversation, so a long one is prefilled again past the host tier). Production was restored and verified after the window (qwen-4 and muse-1.5 both answered, Radiance 2.14.0).

### Stock weights and tests

- Weights: [freqmodn/Muse-Glimmer-1.5-30B-iq4r-v4-df2](https://huggingface.co/freqmodn/Muse-Glimmer-1.5-30B-iq4r-v4-df2), calibrated IQ4R-V4 with the DFlash2 drafter, 26.2 GB.
- Against our 5-bit build over 42,655 positions it picks the same token 93.8% of the time (keptn 94.9%, the INT4 build 91.2%) at perplexity 4.177 against 4.182.
- Chosen over [keptn's one-card file](https://huggingface.co/keptn/muse-glimmer-1.5-30b-ktq): same 365 of 400, but it reads prompts 58% faster, answers first in 211 ms against 302 and needs no third-party plugins. keptn's is 11 to 16% faster from 4 requests up, and its uncensored twin runs at the same speed.
- On stock 2.12.0 (2026-12-22) against keptn's second revision (m555, plugins r0.7.4): quick QualityBench 362 against 362 of 400 (GSM8K recounted as above; 3 below the 2.11.0 runs, within the noise between runs), prompts read at 2.2K against 1.4K tok/s, keptn's 7 to 20% faster at 4 to 8 requests.
- The 4-bit build from Meta's INT4 files decodes 9 to 23% faster but follows the 5-bit model less closely and needs two more engine patches.
- `draft-hybrid: "on"` gave 218 against 141 tok/s on a 20K repetitive context and 151 against 92 on a code edit, and little on chat (65 against 62; 5-bit build).
- Rehearsed beside qwen-4 on 2026-12-20: tools 12/12 single and concurrent, vision 2/2, 0 of 32 tool-call replies leaked a header, and 5 of 5 codes found in 17K, 50K and 154K tokens of normal text. `qualitygate.py needle --chat-needles` does not work for it: Muse recites that test's random words in its thinking until the token budget ends, at any length.
- Muse writes 2 to 4 times as many tokens as qwen-4 for a typical answer, so it feels slower than the table suggests.

## Mistral 5 Nano, not served

Left out on 2026-12-20: on this card and node it is too slow beside the other models, and no build tested beats Muse on quality.

- Weights: [StillDeadcode/mistral-5-nano-iq8r-rtn](https://huggingface.co/StillDeadcode/mistral-5-nano-iq8r-rtn) (radiance's author), int8 trunk with the original MXFP4 experts, 59.2 GB.
- The experts need about 50 GiB, so they are spread over the card, host RAM and the file itself, and cross the link: 6.8 GB/s measured (PCIe 3.0 board).
- Beside the other models it is far slower than the table's column, which had 28 GiB of host memory for itself. Short probe on 2026-12-20, in a config with all three models:

| Experts on the card / in host RAM / on disk | 1 / 4 / 16 requests, tok/s | 24K prompt, tok/s |
| --- | --- | --- |
| 3 / 19 / 25 GiB (the fleet's default split) | 5.6 / 6.4 / 6.6 | 457 |
| 19 / 19 / 14 GiB, 8,192-token steps | 11.6 / 14.6 / 15.0 | 745 |
| 20 / 19 / 13 GiB, 4,096-token steps | 14.4 / 19.1 / 21.1 | 476 |

The first column gives expert placement in GiB. The next columns show aggregate generation and prompt processing speeds.

- No drafting: each drafted token pulls in experts of its own (4.2 / 5.2 / 5.5 against 5.6 / 6.4 / 6.6 tok/s on the first split).
- Our 3-bit build ([IQ3_XXS experts](https://huggingface.co/Tangenius/NemoChonk-Nano-95B-A7B-Preview-IQ3_XXS-Radiance)) is 1.6 times as fast for one request and 3.5 times at 4, with 356 of 400 on the quick tier. Its experts are a quarter smaller, so card and host RAM should hold all of them. It needs an engine patch that is not ported to 2.11.0 yet.

## qwen-4

### Proposed in PR #8444

- [VND3200/Qwen4-35B-A3B-Unbound-v1.4-Radiance-IQR-V4-DFlash2](https://huggingface.co/VND3200/Qwen4-35B-A3B-Unbound-v1.4-Radiance-IQR-V4-DFlash2) at `22c17aed7dbaea3f78229b3c30ad15217d255b57`, 42.2 GB (42,247,364,608 bytes), SHA-256 `a433c1fab8d3e7bc274c1ddaeb049da9e1ffcb43f32b530a548b4645e89d5747`; IQR-V4 with the DFlash2 drafter.
- Steered microBenchmark 7/48 against 6/48 for the stock model (one seed, not significant).
- On Radiance 2.9.0 with a 1.33M-token floor, its startup report claimed 28.84 GiB and settled with 2.84 GiB free; at the 1.14M-token floor in this PR the pool is about 1.0 GiB smaller, and 2.14.0 with r0.7.17 remains to be re-measured.

### Stock weights and cache

- **Source.** [StillDeadcode/qwen4-35b-a3b-iqr-v4](https://huggingface.co/StillDeadcode/qwen4-35b-a3b-iqr-v4) `iq4r-v4-df2` since 2026-12-07, prefetched by the `qwen4-35b` Model.
- **Model.** Stock Qwen4-35B-A3B in IQ4R-V4 (mean KL 0.0216 against BF16 over 5.5M positions), BF16 vision tower, DFlash2 drafter (depth 7, adaptive window), no MTP head; weights 18.31 GiB.
- **KV since 2026-12-08.** i4r KV at 1M (pool 1,140,736 tokens, claim 28.37 GiB): full QualityBench 3,420 against i6r's 3,424 at 800K (28.36 GiB), needles 3/3 at ~916K, decode step ~14 ms against ~12 ms.
- **Disk.** Its 19 GiB PLE n-gram table is read from the container on disk (`ngram-placement: disk`).
- Against rkcth's IQ4R-v4 on the same harness: full QualityBench 3,424 vs 3,420 items, BetterBench single stream 227.5 tok/s in the fast band.

### Earlier weights and sizing

- [rkcth/Qwen4-35B-A3B-Radiance-IQ4R-v4](https://huggingface.co/rkcth/Qwen4-35B-A3B-Radiance-IQ4R-v4) (mean KL 0.026).
- Sized live on 2026-12-05 (16 sessions, i6r): weights 18.36 GiB; at 640K the claim is 27.77 GiB with 2048-token steps and 26.89 GiB with 1024-token steps.
- 748K with 1024-token steps claims 27.90 GiB and reloaded beside a FileFlows transcode.
- 800K (819200) claims 28.31 GiB (2026-12-06), leaving ~1.9 GiB for a transcode during a reload.
- Before rkcth on 2026-12-05: [davetha's uncensored IQ4R-V4 + DFlash2](https://huggingface.co/davetha/Qwen4-35B-A3B-Uncensored-Radiance-IQ4R-V4-DFlash2), and before that [zihaomu/Qwen4-35B-A3B-Radiance-IQR-V4](https://huggingface.co/zihaomu/Qwen4-35B-A3B-Radiance-IQR-V4) (stock, MTP head, mean KL 0.040).
- KV streaming (`kv-resident`) loads 1M at a 24.69 GiB claim and passed 3/3 needles at ~915K, but decoded 10% (single stream) to 24% (8 sessions) slower than the resident cache on 2.6.0.

### Runtime settings

- Carried over from qwen-3.8 untested: `prefix-resume: nearest`. Snapshot slots: see [qwen-4 snapshots](#qwen-4-snapshots-2026-12-05). The template takes only `xhigh`, `high`, `low` and `off`, so `qwen-4` defaults to `high` and the engine maps a client's `medium` to `high`. Reading the table from disk needs the `libavx` kernel library (`server.kernels`). The Sharp chat template and `preserve_thinking` were qwen-3.8 only and are gone.

### qwen-4 KV and context (2026-12-04)

Live pod, clients blocked; QualityBench quick at the server default effort `high` with a 131K thinking cap, BetterBench 0.6.1, `bench/prodshape.py`.

| | i8, 262K, 8 slots | i6r, 896K, 12 slots |
| --- | --- | --- |
| KV per token, pool | 11.77 KiB, 3.91 GiB | 9.02 KiB, 9.34 GiB |
| Card free once settled | 8.60 GiB (2 GiB headroom) | 1.89 GiB (1.5 GiB headroom) |
| GSM8K / IFEval / MMLU-Pro | 128/132, 45/55, 79/100 | 122/132, 46/55, 80/100 |
| HumanEval+ / MBPP+ / LiveCodeBench v6 | 17/17, 30/38, 13/18 | 17/17, 26/38, 12/18 |
| BFCL / needle | 35/40, 2/2 | 37/40, 2/2 |
| BetterBench aggregate at 8 / 12 | 546 / - | 507 / 630 |
| prodshape (16-98K prompts) at 8 / 12 | - / - | 340 / 385 tok/s, 0 preemptions |

Quality scores show correct answers out of items tested. Throughput pairs show tok/s at 8 and 12 sessions. A dash means no measurement.

- The fleet grants a model one `max-model-len` session of KV, or its `flex.kv.min-tokens` if larger; at the default 262K qwen-4 left 6.6 GiB of the card unused. `max-model-len` now sizes the pool. 1M (1,048,576) did not fit: its activation arena grows with the context too.
- Needles at 10/50/90% of an 800K-token chat prompt: 3/3, ~120 s prefill each.
- i6r's single-stream BetterBench (82 tok/s) ran wholly in the card's slow 27 ms band; the prodshape run after it on the same pod decoded at 11.7 ms, as i8 does. Not re-measured in the fast band.
- i6r costs 7 of 402 items on the quick tier (a tenth of each task, not a paired test); GSM8K (-6) and MBPP+ (-4) carry it.

### qwen-4 scheduler trial (2026-12-06)

Three settings from an outside review, each live for 30 minutes under the same load: a full QualityBench MMLU-Pro pass at 16 concurrent plus Hermes, on rkcth IQ4R-v4 at 800K, every arm restarted until the decode step was in the fast band (11.8-12.6 ms). Time to 950 of 1000 MMLU-Pro items, Hermes' median time to first token, and `store_full` snapshot evictions over each arm's 30 minutes (one run an arm):

| arm | 950 items | Hermes TTFT p50 (n) | `store_full` evictions |
| --- | --- | --- | --- |
| defaults (`sched-policy: latency`, `busy-prefill-chunk: auto`, 32 slots) | 1679 s | 1.76 s (23) | 0 |
| `sched-policy: throughput` | 1493 s | 2.62 s (11) | 0 |
| throughput, 48 slots | 1649 s | 2.96 s (8) | 0 |
| throughput, `busy-prefill-chunk: 512` | 1705 s | 4.27 s (25) | 0 |
| all three | 1668 s | 2.98 s (9) | 0 |

Lower times are better. Parentheses give the number of Hermes requests.

Kept the defaults. `throughput` reached 950 items 11% sooner, but that is one run, and the two throughput arms that differ only in snapshot slots already differ by 10%, so the gain is unconfirmed; it also raised Hermes' median time to first token from 1.76 s to 2.62 s. `throughput` admits the request with the least prefill left first, which would put the bench's short prompts ahead of Hermes' turns (admission order was not measured here). The 512-token chunk cap gave Hermes the slowest first token. No arm evicted a snapshot for a full store, so the 16 extra slots were never needed.

### qwen-4 snapshots (2026-12-05)

A prefix hit on qwen-4 resumes only from a linear-state snapshot at or below it; with none, the cached attention blocks are recomputed too (`radiance:prefix_hit_cuts_total{reason="no_snapshot"}`). On 2.5.0 the host tier held ~160 sessions against 16 snapshot slots of 70.08 MiB (1.10 GiB pinned), 60 MiB of each the f32 GDN state.

Since 2026-12-11 `geometric-backoff` with 128 slots (5.0 GiB pinned), replacing `tip-only` with 32. Replay of 14 sessions of 30-120K tokens on a shared 24K head, six concurrent turns, some rewriting their last ~4K tokens, plus four new sessions on the head (radiance 2.9.0, no agent traffic, prodshape 3 runs at 8 sessions):

| | tip-only, 32 (two runs) | geometric-backoff, 128 |
| --- | --- | --- |
| Wall time of the turns | 274 s, 251 s | 77 s |
| Cached tokens recomputed for lack of a snapshot | 1.24M, 1.23M | 0.12M |
| TTFT p50, appended / rewritten turn | 6.7 / 38 s, 6.7 / 32 s | 3.9 / 4.5 s |
| Single stream, tok/s | 177, 179 | 188 |
| prodshape aggregate, tok/s | 353, 347 | 342 |

Commas separate runs. Slashes separate appended and rewritten turns.

The VRAM claim stays 28.37 GiB; the pod peaks at 27.7 GiB against ~24, and control-1 kept 15 GiB available.

Baseline, production Saturday 12-05 09:00-15:00 (779 requests, 0 preemptions, at most 8 running): 535 `no_snapshot` cuts, 2.45M of 34.8M prompt tokens recomputed (7.0%), 62 `store_full` snapshot evictions (0.080 a request). The mean cut is 4.6K tokens: evicted session tips (a whole context) mixed with shared heads such as a system prompt, whose snapshot `tip-only` retires once the session that took it moves on. More slots spare only the tips; the default `geometric-backoff` keeps a session's earliest snapshot too, at ~9 slots per 100K session on qwen-3.8 ([radiance-2026-11.md](radiance-2026-11.md#cache)).

2.6.0's `checkpoint-dtype: bf16` stores the f32 state at half width (the live state stays f32; a resume rounds it once), so a slot is ~40 MiB: 128 pin 5.0 GiB, the former 32 (upstream's suggested count at tp 1) 1.25 GiB. Fixed, not auto: upstream saw KFD evict the GPU queues at 320 auto slots. Re-measure on a Saturday whose whole 09:00-15:00 window falls after the rollout and the bench gates, as instant queries at 15:00:

```promql
sum(increase(radiance:prefix_hit_cut_tokens_total{model_name="qwen-4"}[6h]))
  / sum(increase(vllm:prompt_tokens_total{model_name="qwen-4"}[6h]))
sum(increase(radiance:prefix_cache_ckpt_evictions_by_reason_total{model_name="qwen-4",reason="store_full"}[6h]))
  / sum(increase(vllm:request_success_total{model_name="qwen-4"}[6h]))
```

Back to `tip-only` with 32 slots if the needle gate fails or neither ratio drops.

### qwen-4 control vectors (2026-12-11)

[Code0000/qwen4-35b-a3b-control-vectors](https://huggingface.co/Code0000/qwen4-35b-a3b-control-vectors) (CAST v3, layers 23-28), fetched by the `qwen4-35b-control-vectors` Model. QualityBench on GSM8K, IFEval, MMLU-Pro, HumanEval+, MBPP+ and BFCL, 131K thinking cap, same items with and without:

| | off | on |
| --- | --- | --- |
| Full, radiance 2.7.0, an earlier version of the vectors: correct of 3,802 | 3,290 | 3,277 |
| tokens per reply (mean) / replies at the token cap | 1,575 / 20 | 533 / 0 |
| Quick, radiance 2.9.0, v1.0.3: correct of 382 | 331 | 333 |
| tokens per reply (mean) / replies at the token cap | 1,514 / 2 | 642 / 0 |

Compare off and on within each run. The full and quick runs used different vector versions and question sets.

- Off by default since 2026-12-11: on the full run's LiveCodeBench v6 the earlier version solved 80 of 169 problems against 109 without (37 lost, 8 gained, p < 0.0001): easy 41 against 42 of 43, medium 27 against 35 of 51, hard 12 against 32 of 75. 28 of the unsteered replies hit the cap, none of the steered. An engine crash had cut that run at 169 of 175 replies, so it was scored only after the merge. v1.0.3 never ran it: any version must pass LiveCodeBench before it goes on.
- No other task differs significantly in the full run. The saving is the long tail of thinking; median reply lengths barely move, except IFEval's (1,108 to 907).
- The claim stays 28.37 GiB.
- Not tested: long agent sessions. BFCL went 365 to 360 of 400 in the full run and stayed at 35 of 40 in the quick one; upstream reports -4 points on it (25 prompts).

### qwen-4 draft depth (2026-12-17 and 12-20)

Radiance 2.9.0, the 1215 container, one run each with live traffic on top. BetterBench aggregate tok/s, prodshape at 8 sessions, QualityBench quick (IFEval, MMLU-Pro, HumanEval+, MBPP+, BFCL, LiveCodeBench):

| | depth 7 (container) | depth 3 | load-aware depth |
| --- | --- | --- | --- |
| BetterBench 1 / 8 / 16 | 203 / 557 / 701 | 202 / 614 / 748 | 196 / 667 / 798 |
| prodshape tok/s (TTFT p50) | 343 (1.25 s) | 366 (1.01 s) | 319 (1.25 s) |
| QualityBench quick | 46/81/17/30/36/13 | 48/80/17/28/36/12 | 45/80/17/30/36/11 |

Quality counts follow the six suites listed above. BetterBench shows aggregate tok/s at each concurrency.

Radiance 2.11.0, 2026-12-20, same method. Depth 7 ran in two parts, since the laptop lost its network: prodshape, the replay and LiveCodeBench are from about two hours later.

| | depth 7 (container) | depth 3 |
| --- | --- | --- |
| BetterBench 1 / 8 / 16 | 220 / 590 / 738 | 206 / 631 / 783 |
| prodshape tok/s (TTFT p50) | 381 (0.82 s) | 369 (1.00 s) |
| agent replay | 74 s | 76 s |
| QualityBench quick, with GSM8K | 126/48/79/17/28/36/13 | 129/44/82/17/29/35/12 |

Quality counts start with GSM8K, followed by the same six suites. Lower replay time is better.

- Depth 7 stays (owner, 2026-12-20): on 2.11.0 depth 3 shows no gain on long agent sessions, and its gain on short prompts at 16 sessions is within the noise (below). 2.11.0 itself raised prodshape at depth 7 from 343 to 381. Needles 3/3 on every arm except depth 7 on 2.9.0, where they were not run. The 1215 card recommends 3 for 2x R9700.
- Load-aware depth (`draft-depth-load: on` with `draft-depth: adaptive`, `draft-window: fixed` and `draft-coupling: on`; needs `spechub` in `server.kernels`) wins on BetterBench's short prompts and loses on prodshape's long ones.
- `RADIANCE_HC_WRITE_READ=0` on top of depth 3: no gain at 8 or 16 sessions (594 / 755, prodshape 358).

### qwen-4 builds (2026-12-11 to 2026-12-18)

Method: one R9700 at 210 W, live traffic on top, one run each. Each build served as `qwen-4` for its arm (llmkube's entry renamed `q4-base` so the config could set `qwen-4`'s `model`), at depth 3 unless noted, with the KV floor moved by the file size so every arm claims the same VRAM. Needles 3/3 before each bench. QualityBench quick: GSM8K / IFEval / MMLU-Pro / HumanEval+ / MBPP+ / BFCL / LiveCodeBench of 132/55/100/17/38/40/18; Noise, from two pairs of identical runs (depth 3, and depth 7 on 2.9.0, whose repeat gave 201 / 562 / 632 and prodshape 335): 8 sessions within 1%, 16 sessions up to 10%, prodshape up to 2.4%, 1-4 sessions up to 40% with daytime traffic, quick quality up to 3 a task.

| build (radiance 2.9.0) | BetterBench 1 / 8 / 16 | prodshape 8 (TTFT p50) | QualityBench quick |
| --- | --- | --- | --- |
| StillDeadcode IQ4R 1215 | 202 / 614 / 748 | 366 (1.01 s) | 128/48/80/17/28/36/12 |
| StillDeadcode IQ4R 1215, repeat (2026-12-18 12:44, daytime) | 120 / 611 / 744 | 359 (0.82 s) | 126/47/81/17/26/36/12 |
| davetha Swift IQ4R | 165 / 631 / 711 | 393 (1.14 s) | 124/45/83/17/30/35/8 |
| VND3200 Unbound v1.4 IQR-V4 (uncensored) | 212 / 626 / 798 | 401 (1.18 s) | 128/49/75/17/29/36/7 |
| NeuralNotwerk Heretic-v2 IQ4R attn8 e4m3 (uncensored) | 216 / 348 / 423 | 376 (1.27 s) | 126/48/80/17/30/37/12 |
| davetha uncensored IQ4R, 12-05 drafter | 208 / 618 / 777 | 240 (3.28 s) | 122/46/82/17/31/35/11 |
| F1nderr2 Fable-5-Coding IQ4R, MTP drafter | 220 / 665 / 813 | 389 (1.08 s) | 126/47/79/15/31/37/9 |
| davetha Swift MX3.2 (36.9 GiB, 1.75M-token floor) | 197 / 569 / 693 | 376 (0.67 s) | 128/46/81/16/32/35/10 |
| StillDeadcode IQ4R-L 1215 (41.8 GiB, 930K-token floor) | 198 / 602 / 751 | 351 (1.02 s) | 128/44/82/17/30/36/12 |
| StillDeadcode IQ3R-L 1215 (39.4 GiB, 1.33M-token floor), daytime | 149 / 501 / 704 | 361 (0.82 s) | 125/47/80/17/28/35/10 |
| StillDeadcode IQ5R-S 1215 (43.0 GiB, 512K context: at 1M one session leaves the experts 0.8 GiB short) | 201 / 591 / 723 | 363 (0.98 s) | 127/45/79/17/30/36/11 |

Throughput is in tok/s. Quality counts follow the seven suites in the method above.

- Swift on 2026-12-15 (depth 7, against the pre-1215 IQ4R): 618 / 748 at 8 / 16 against 600 / 758, prodshape 343 against 346, LiveCodeBench 12 against 11 of 18, and about a third of the tokens (IFEval 1,575 against 6,635 a reply, MMLU-Pro 829 against 2,205).
- Swift and Unbound beat the base on prodshape (+7%, +10%) and lose on LiveCodeBench; Unbound also on MMLU-Pro. Heretic-v2 keeps the quality but loses 43% at 8 sessions on BetterBench (prodshape +3%). davetha's uncensored build carries the pre-1215 drafter and loses 34% on prodshape. Fable-5-Coding (a coding fine-tune with an MTP head) is the fastest on BetterBench but does not code better here; its pod hit a GPU memory fault during HumanEval+ and the failed requests were retried. The IQ3R-L to IQ5R-S sizes score within noise of IQ4R; the larger ones only cost cache room. No switch, and the full QualityBench on the finalists was skipped (owner, 2026-12-20).

KTQ (keptn's `ktq-v1` trellis format through the radiance-ktq plugins, Apache-2.0, on the stock image) on 2026-12-11, radiance 2.9.0 + r0.6.6, m401 against the IQ4R of that day (depth 7):

| | IQ4R | KTQ m401 MTP | KTQ m401 DFlash2 |
| --- | --- | --- | --- |
| BetterBench 1 / 8 / 16 | 215 / 611 / 775 | 223 / crashed / 792 | 222 / 610 / 766 |
| prodshape 8 (TTFT p50) | 365 (0.86 s) | 391 (0.88 s) | 384 (1.06 s) |
| QualityBench quick, correct of 382 | 331 | 335 | same weights as MTP |
| 32K prefill tok/s / max context | 7,677 / 1M | 7,176 / 896K | 7,129 / 896K |

- Not switched: the quality gap is within chance and the rule is clearly better quality at similar speed. The MTP crash was the gemm GPU memory fault also seen on IQ4R.
- Radiance 2.10.1 refuses our IQR experts on gfx1201 (radiance #1343), but KTQ models load on it through KTQ's own MoE plugin. 2026-12-18, stock 2.10.1 + r0.6.14, m400 DFlash2 at keptn's tp1 settings (depth 7, coupled, traversal verify), 896K: BetterBench 226 / 601 / 728, prodshape 293 (TTFT p50 2.14 s), agent replay 97 s against IQ4R depth 3's 81 s with the same prefix hits (prefill about 15-20% slower, single-session decode 185 against 173 tok/s), needles 3/3, QualityBench quick 124/46/83/16/30/36/9. m464 DFlash2, same settings: BetterBench 227 / 585 / 656, prodshape 353 (1.07 s), needles 3/3, QualityBench quick 124/46/79/17/28/37/12. Neither beats IQ4R on 2.9.0.

saber-engine 26.12.4.1 (FITQ packs, radiance suspended), 2026-12-18. Three earlier nights failed before a bench ran, on an llmkube config refusal, the Renovate rename (#8026) and saber's `--fn-pin auto`, which only accepts 24 CPUs (the pod sees 12; `--fn-pin off`). Launch80 stock FITQ (30.5 GiB): BetterBench 243 / 610 / 606, prodshape 37 tok/s (TTFT p50 10.0 s) against radiance's 366, the agent replay 1,106 s against 81 s, QualityBench quick 129/42/82/17/28/34 without LiveCodeBench (its scoring container crashed). saber wins one short request and loses every long, prefix-sharing session by about 10x. The Swift, ThinkingCap and Swift Uncensored packs (37.3 GiB) ran out of VRAM at start with the stock pack's 1M context.

## Prefix cache across restarts (2026-12-03)

`--prefix-cache-save` is ours ([radiance#797](https://codeberg.org/StillDeadcode/radiance/pulls/797), for [#391](https://codeberg.org/StillDeadcode/radiance/issues/391)), upstream since 2.6.0; before that the pod ran our `pcs-<sha>` builds of 2.4.1 and 2.5.0. On a graceful stop or a swap's unload each model writes its host tier, snapshots and session rows to its own file on PVC `radiance-prefix-cache` (`/prefix-cache`); the next load of that model reads it once and deletes it. The identity includes the engine version, so an image bump starts cold once.

Live test on the card (12-03): two 30K-word conversations, 4.18 GiB saved in 7.0 s on SIGTERM, loaded in 2.1 s; after the restart they started in 1.15 s and 0.41 s against 6.0 s for a fresh one. The InferenceService has no `terminationGracePeriodSeconds`, so the pod stops within 30 s: a save that runs past it (a full tier is ~25 GiB) leaves only a `.tmp`, never read, and the next start is cold as before. A full qwen-4 tier saved within it on 12-05: 17.18 GiB (162 sessions, 16 snapshots), loaded in 16.9 s; on 12-11 ~16 GiB took 33-36 s at 32 and at 128 slots alike, so a rollout or eviction with a full tier starts cold. For a planned restart: `kubectl -n ai delete pod -l app=radiance --grace-period=120`.

## Outside git

Clients configured on PVCs or in apps name the model themselves. The clients in git use `qwen-4-auto` since 2026-12-04 (Hermes managed config, Karakeep, kguardian). Kritika's fallback names the `resident` pool instead (see [Swapping](#swapping)): it rides whichever model is loaded. `muse-1.5-auto` routes Muse's effort the same way; call `muse-1.5` by name for a fixed effort (default `high`). `inkling-2-mini` is gone; a client that still names it gets a 404. Home Assistant's key may call only `qwen-4-auto` (`agentgateway/app/clients.yaml`).

## Rollback

`muse-1.5` holds the service's `modelRef`. To serve only qwen-4, make `qwen4-35b` the `modelRef` and `qwen4-35b-model-cache` the `modelCache.claimName`, and drop its `additionalModels` entry: its files move from `/radiance-m1/models` to `/models` (its `control-vector-file`) and its `models` key becomes `qwen4-35b`, with `qwen-4` and `default` as aliases. Then remove Muse's Model, its `models` entry, its backend in `agentgateway/app/models.yaml`, its three `modelcatalog.yaml` rates and its name in the `AgentgatewayRequestsFailing` mute regex. Back to Inkling: revert the commit; its file downloads again.
