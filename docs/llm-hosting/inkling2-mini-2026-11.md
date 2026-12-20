# Inkling 2 Mini on radiance (2026-11)

`inkling-2-mini` replaced `qwen-3.8` as the local model on control-1's R9700 (gfx1201, 32 GB) on 2026-11-24. Since 2026-12-04 `qwen-4` (Qwen4-35B-A3B) is the primary model of the same radiance process (`qwen-4-auto`, the `default` alias) and Inkling is served on demand: see [qwen-4, the primary model](#qwen-4-the-primary-model).

## Engine and model

- Image: upstream `docker.io/stilldeadcode/radiance`, which since 2.6.0 carries our `--prefix-cache-save` (see [Prefix cache across restarts](#prefix-cache-across-restarts-2026-12-03)). Our PR [#613](https://codeberg.org/StillDeadcode/radiance/pulls/613) was closed unmerged on 11-27 and landed unchanged in 2.4.0: the `moe_gather_inv` slot table, packed 8-row verifies, live prefill splits, the compact verify workgroup and keyed WMMA mixed passes. `RADIANCE_REL_VARIANT=2` and spizzerp's `RADIANCE_REL_COMPACT_MIN=1` ([Tangenius/radiance#1](https://codeberg.org/Tangenius/radiance/pulls/1)) are off by default and set in `models/radiance.yaml`. Until 2.4.1 we ran our own `attnrel-<sha>` build of 2.3.0 plus #613; the dated sections below measure those builds.
- After an image bump, from `docs/llm-hosting`: `python3 bench/qualitygate.py needle --model inkling-2-mini --chat-needles` (and `--model qwen-4`), then `bench/prodshape.py --levels 8` with 0 preemptions. The card holds one engine, so a bench means stopping production.
- Model: upstream's [StillDeadcode/inkling-2-mini-iq4r-v4](https://huggingface.co/StillDeadcode/inkling-2-mini-iq4r-v4), a ready `.rad` (IQR-V4 experts, DFlash2 drafter, vision tower). 2.3.0 refuses the older NVFP4/DSpark containers by name.

## Config and why

The engine takes only `--config`: llmkube's radiance runtime renders it from `spec.radianceConfig` in `kubernetes/apps/ai/llmkube/models/radiance.yaml`, with each key's reason beside it. A change rolls the pod through `rolloutPolicy`. The adaptive draft window beat a fixed one by 7-14%.

## Measurements (2026-11-23, 210 W cap)

- KV pool: 501K tokens at 8 slots, 466K at 16 (the drafter's own KV takes 2.9 GiB).
- BetterBench 0.6.1 vs qwen 1.17.0: single stream 20-60% faster by category, cold prefill ~5,000 vs ~2,100 tok/s; aggregate C1/2/4/8 119/165/197/245 vs 89/161/218/254.
- Quality: GSM8K 143-147/150, tools 12/12, vision 2/2, needles 9/9 at 20K/60K/200K through `/v1/chat/completions`. Raw `/v1/completions` without the chat template invents the code: always serve through the chat API.
- prodshape (production-shaped agent sessions, ~52K-token prefixes), aggregate tok/s at 1/4/8 sessions: 50 / 80 / 72 (#608 build at 8: 72.1, 0 preemptions, TTFT p50 2.6 s, ITL p50 83 ms), against qwen 1.17.0's 50 / 96 / 99. At 12: 47-53 tok/s, TTFT p50 19-28 s, 11-15 preemptions. BetterBench's short prompts favour Inkling (275 vs 254 at 8); long sessions favoured qwen by ~27% on that build, superseded by the 2026-11-24 numbers below. Chosen for the faster single stream and prefill.
- Thinking cannot be turned off: `reasoning_effort: none`, top level or in `chat_template_kwargs`, still gives ~45 reasoning tokens before the answer; `enable_thinking: false` is ignored. From `docs/llm-hosting`, run `python3 bench/qualitygate.py needle --model inkling-2-mini --chat-needles` to use the chat template with a 1,024-token output budget. Until 2026-12-05 8-ball escalated decision's (Flash) unsure answers here (now to qwen-4 with thinking off) with `reasoning_tokens = 512` (eightball config.toml): radiance sends the end of thinking as an empty token, so 8-ball finds the answer through the usage reasoning count. On 600 decision cases the thinking ran past 128 tokens 83 times and past 512 tokens 3 times.
- At the card's own 32K/4,096 conditions we measure 102 tok/s with the drafter and 64 without (card: 217 and 87). Our R9700 runs a 210 W cap (default 300 W), which the engine reports as the binding clock limit; the card's power setting is unknown.
- Raw logs: `~/.local/state/radiance-tune/{2026-11-23,next-inkling,gate-inkling}/` on the owner's laptop.

## Measurements (2026-11-24, same card, 210 W cap, same node for every pair)

prodshape at 8 sessions, aggregate tok/s: #608 build 72.8; replay fix and packed verify 75.0; compact verify workgroup 88.3; with the draft policy 94; with kernel variant 2 107.9 mean of 4 runs (best 111.5, ITL p50 33 ms, 0 preemptions). qwen 1.17.0: ~99. At 1 session all builds are 55-57.

Code and JSON generation (8 prompts, greedy, thinking off), aggregate tok/s, qwen vs this build: short prompts 1 session 113 vs 129, 8 sessions 297 vs 340; ~50K-token real-text prefixes 8 sessions ~203 vs 209 (run to run spread ~10%). The drafter pays on predictable text (+59% at 1 session, +14-21% at 8 against drafter off) and costs ~10% on synthetic filler.

Quality against the #608 build: drafter-off greedy output identical token for token on 60 samples (100%, and 100% between two #608 runs); GSM8K 146/150 (#608 145/150); tools 12/12 alone and 5 at once; vision 2/2; needles 9/9 plus cached prefix. KLD does not exercise the decode kernels (64-token prefill batches). Drafter-on greedy agreement between any two builds, or warm against cold on one build, is only 35-80%: speculative decoding changes tokens on long generations.

12 slots stay worse (49-52 tok/s, TTFT 27-35 s, 5-7 preemptions): the ~483K-token pool, not the engine, is the limit.

## Measurements (2026-11-25, compact-min, same card, 210 W cap)

`attnrel-d34cc357`, `RADIANCE_REL_VARIANT=2` in every arm; baseline u2 vs `RADIANCE_REL_COMPACT_MIN=1` arms c1 and c2 (u1 lost to a port clash).

| Workload | Baseline | Compact-min | Change |
| --- | --- | --- | --- |
| Code context, 1 session at 101K (run 1 / run 2) | 131.4 / 63.2 | 141.6 / 81.4 | +8% / +29% |
| Code context, 2 sessions at 30K | 156.9 / 128.7 | 172.3 / 140.6 | +10% / +9% |
| Code context, 4 sessions at 43K | 206.8 / 195.8 | 210.3 / 183.9 | neutral |
| prodshape aggregate, 1 / 2 / 4 sessions | 53.9 / 70.3 / 93.8 | 54.4 / 80.9 / 97.0 | +1% / +15% / +3% |

Gates with compact-min on: drafter-off agreement 100% (0/60, warm vs cold 20/20), GSM8K 146/150, tools 12/12 single and concurrent, vision 2/2, needles pass at 200K.

## Measurements (2026-11-27, radiance 2.3.0, IQR-V4 + DFlash2, same card, 210 W cap)

`attnrel-cf02edae` with `checkpoint-draft-window: true` against the 2.3.0 image and our previous production (`attnrel-d34cc357`, NVFP4 + DSpark). Benched alone on the card (KV pool 910K tokens).

| Workload | Stock 2.3.0 | Production before | This build |
| --- | --- | --- | --- |
| Code context, 1 session at 42K / 101K | 120.6 / 83.0 | - | 161.5 / 119.9 |
| Code context, 8 sessions at 50K | 145.3 | 226 | 318.0 |
| prodshape aggregate, 1 / 8 sessions (TTFT p50 at 8) | 60.2 / 83.0 (4.14 s) | - / 109.7 | 62.4 / 125.7 (3.07 s) |

- BetterBench single stream: combined 186.8 tok/s, TTFT p50 85 ms; 8 concurrent 460.5 tok/s aggregate; prefill 5,040-5,300 tok/s up to 16K, 4,470 at 64K.
- Gates: GSM8K 144/150, tools 12/12 single and concurrent, vision 2/2, needles at 20K/60K/200K plus cached prefix. QualityBench quick against the previous container passes the paired gate on 7/7 tasks.
- saber-engine on Inkling, same day and card: about half of this build's throughput and no tools or vision ([alt-engines-2026-11.md](alt-engines-2026-11.md#saber-engine-on-inkling-2-mini-2026-11-27)).

## qwen-4, the primary model

radiance 2.x serves several models from one process (upstream `docs/MULTIMODEL.md`). `qwen-4` (Qwen4-35B-A3B, `qwen4_moe`, replaced `qwen-3.8` on 2026-12-04) is the second entry of the fleet config; agentgateway sends it to the same Service (a second backend in `agentgateway/app/models.yaml`).

- Weights: [StillDeadcode/qwen4-35b-a3b-iqr-v4](https://huggingface.co/StillDeadcode/qwen4-35b-a3b-iqr-v4) `iq4r-v4-df2` since 2026-12-07, prefetched by the `qwen4-35b` Model: stock Qwen4-35B-A3B in IQ4R-V4 (mean KL 0.0216 against BF16 over 5.5M positions), BF16 vision tower, DFlash2 drafter (depth 7, adaptive window), no MTP head; weights 18.31 GiB; since 2026-12-08 i4r KV at 1M (pool 1,140,736 tokens, claim 28.37 GiB): full QualityBench 3,420 against i6r's 3,424 at 800K (28.36 GiB), needles 3/3 at ~916K, decode step ~14 ms against ~12 ms. Its 19 GiB PLE n-gram table is read from the container on disk (`ngram-placement: disk`). Against rkcth's IQ4R-v4 on the same harness: full QualityBench 3,424 vs 3,420 items, BetterBench single stream 227.5 tok/s in the fast band. Before that, [rkcth/Qwen4-35B-A3B-Radiance-IQ4R-v4](https://huggingface.co/rkcth/Qwen4-35B-A3B-Radiance-IQ4R-v4) (mean KL 0.026). Sized live on 2026-12-05 (16 sessions, i6r): weights 18.36 GiB; at 640K the claim is 27.77 GiB with 2048-token steps and 26.89 with 1024; 748K with 1024 claims 27.90 and reloaded beside a FileFlows transcode; 800K (819200) claims 28.31 (2026-12-06), leaving ~1.9 GiB for a transcode during a reload. Before that the same day: [davetha's uncensored IQ4R-V4 + DFlash2](https://huggingface.co/davetha/Qwen4-35B-A3B-Uncensored-Radiance-IQ4R-V4-DFlash2), and before that [zihaomu/Qwen4-35B-A3B-Radiance-IQR-V4](https://huggingface.co/zihaomu/Qwen4-35B-A3B-Radiance-IQR-V4) (stock, MTP head, mean KL 0.040). KV streaming (`kv-resident`) loads 1M at a 24.69 GiB claim and passed 3/3 needles at ~915K, but decoded 10% (single stream) to 24% (8 sessions) slower than the resident cache on 2.6.0.
- Carried over from qwen-3.8 untested: `prefix-resume: nearest`. Snapshot slots: see [qwen-4 snapshots](#qwen-4-snapshots-2026-12-05). The template takes only `xhigh`, `high`, `low` and `off`, so `qwen-4` defaults to `high` and the engine maps a client's `medium` to `high`. Reading the table from disk needs the `libavx` kernel library (`server.kernels`). The Sharp chat template and `preserve_thinking` were qwen-3.8 only and are gone.
- The two never fit on the card together. A request for the one not loaded takes the card once the other has served its quantum (5-30 s) and drained (30 s; open streams are then cut). The leaving model unloads (`park: unload`) and saves its prefix cache, so the pod pins one model's host memory at a time. Under mixed traffic the two swap back and forth.
- Equal priority, no `ttl`.
- `warm-up: false`: nothing loads at start. The pod is ready before Inkling is, and the first request waits for its load (up to `load-timeout`, 120 s).
- Do not send `qwen-4` before the Model reads Ready: a missing file fails only qwen's load, but the attempt can still reclaim Inkling's free KV.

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

Radiance 2.11.0, 2026-12-20, same method:

| | depth 7 (container) | depth 3 |
| --- | --- | --- |
| BetterBench 1 / 8 / 16 | 220 / 590 / 738 | 206 / 631 / 783 |
| prodshape tok/s (TTFT p50) | 381 (0.82 s) | 369 (1.00 s) |
| agent replay | 74 s | 76 s |
| QualityBench quick, with GSM8K | 126/48/79/17/28/36/13 | 129/44/82/17/29/35/12 |

- Depth 7 stays (owner, 2026-12-20): on 2.11.0 depth 3 gains only on short prompts and loses on long agent sessions. 2.11.0 itself raised prodshape at depth 7 from 343 to 381. Needles 3/3 on every arm. The 1215 card recommends 3 for 2x R9700.
- Load-aware depth (`draft-depth-load: on` with `draft-depth: adaptive`, `draft-window: fixed` and `draft-coupling: on`; needs `spechub` in `server.kernels`) wins on BetterBench's short prompts and loses on prodshape's long ones.
- `RADIANCE_HC_WRITE_READ=0` on top of depth 3: no gain at 8 or 16 sessions (594 / 755, prodshape 358).

### qwen-4 builds (2026-12-11 to 2026-12-18)

Method: one R9700 at 210 W, live traffic on top, one run each. Each build served as `qwen-4` for its arm (llmkube's entry renamed `q4-base` so the config could set `qwen-4`'s `model`), at depth 3 unless noted, with the KV floor moved by the file size so every arm claims the same VRAM. Needles 3/3 before each bench. QualityBench quick: GSM8K / IFEval / MMLU-Pro / HumanEval+ / MBPP+ / BFCL / LiveCodeBench of 132/55/100/17/38/40/18; LiveCodeBench alone swings ±3 between identical runs. The base repeat sets the noise: 8 / 16 sessions and prodshape within 2%, 1-4 sessions up to 40% with daytime traffic, quick quality ±2 a task.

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

- Swift on 2026-12-15 (depth 7, against the pre-1215 IQ4R): 618 / 748 at 8 / 16 against 600 / 758, prodshape 343 against 346, LiveCodeBench 12 against 11 of 18, and about a third of the tokens (IFEval 1,575 against 6,635 a reply, MMLU-Pro 829 against 2,205).
- Swift and Unbound beat the base on prodshape (+7%, +10%) and lose on LiveCodeBench; Unbound also on MMLU-Pro. Heretic-v2 keeps the quality but loses 43% at 8 sessions on BetterBench (prodshape +3%). davetha's uncensored build carries the pre-1215 drafter and loses 34% on prodshape. Fable-5-Coding (a coding fine-tune with an MTP head) is the fastest on BetterBench but does not code better here. The IQ3R-L to IQ5R-S sizes score within noise of IQ4R; the larger ones only cost cache room. Finalists get the full QualityBench before any switch.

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

### qwen-3.8 against Inkling (2026-11-27, same build, same card)

BetterBench 20 passes a category; QualityBench quick, thinking on at effort medium, on the same items (Inkling's run on `attnrel-495db507`).

| | inkling-2-mini | qwen-3.8 |
| --- | --- | --- |
| Single stream, combined decode tok/s | 186.8 | 129.5 |
| 1 / 2 / 4 / 8 concurrent, aggregate tok/s | 175 / 241 / 341 / 461 | 117 / 203 / 288 / 329 (6 slots) |
| Prefill at 2K / 16K / 64K, tok/s | 5,036 / 5,242 / 4,472 | 2,424 / 2,285 / 1,970 |
| GSM8K / IFEval / MMLU-Pro | 130/132, 46/55, 76/100 | 130/132, 47/55, 79/100 |
| HumanEval+ / MBPP+ / LiveCodeBench v6 | 17/17, 29/38, 10/18 | 17/17, 31/38, 12/18 |
| BFCL / needle | 36/40, 2/2 | 38/40, 2/2 |

qwen scores equal or one to three items higher on every task; every paired 95% interval includes 0 (gate T5 7/7). Inkling decodes 45% faster and prefills twice as fast, but writes 2.5-3x the mean tokens on IFEval, MMLU-Pro and MBPP+. A QualityBench run against a bench pod needs a `/health` keepalive through the port-forward: its requests do not stream, and an idle tunnel dropped all of them at ~575 s.

## Prefix cache across restarts (2026-12-03)

`--prefix-cache-save` is ours ([radiance#797](https://codeberg.org/StillDeadcode/radiance/pulls/797), for [#391](https://codeberg.org/StillDeadcode/radiance/issues/391)), upstream since 2.6.0; before that the pod ran our `pcs-<sha>` builds of 2.4.1 and 2.5.0. On a graceful stop or a swap's unload each model writes its host tier, snapshots and session rows to its own file on PVC `radiance-prefix-cache` (`/prefix-cache`); the next load of that model reads it once and deletes it. The identity includes the engine version, so an image bump starts cold once.

Live test on the card (12-03): two 30K-word conversations, 4.18 GiB saved in 7.0 s on SIGTERM, loaded in 2.1 s; after the restart they started in 1.15 s and 0.41 s against 6.0 s for a fresh one. The InferenceService has no `terminationGracePeriodSeconds`, so the pod stops within 30 s: a save that runs past it (a full tier is ~25 GiB) leaves only a `.tmp`, never read, and the next start is cold as before. A full qwen-4 tier saved within it on 12-05: 17.18 GiB (162 sessions, 16 snapshots), loaded in 16.9 s; on 12-11 ~16 GiB took 33-36 s at 32 and at 128 slots alike, so a rollout or eviction with a full tier starts cold. For a planned restart: `kubectl -n ai delete pod -l app=radiance --grace-period=120`.

## Outside git

Clients configured on PVCs or in apps name the model themselves. The clients in git use `qwen-4-auto` since 2026-12-04 (Hermes managed config, Karakeep, kguardian, Kritika's fallback). `inkling-2-mini-auto` was removed on 2026-12-17; a client that still names it gets a 404. Home Assistant's key may call only `qwen-4-auto` (`agentgateway/app/clients.yaml`).

## Rollback

Serve `qwen-4` as the main model: point the clients outside git at it; the gateway already routes it. To drop it, remove its `additionalModels` and `models` entries from `models/radiance.yaml`, its backend in `agentgateway/app/models.yaml`, its two `modelcatalog.yaml` rates and the `AgentgatewayRequestsFailing` mute regex. The Swift 1.5 stack (W4A16 Model, rad-convert Job, `qwen38-27b-vllm` InferenceService) is gone: bringing it back means reverting that commit and porting its flags to 2.x keys.
