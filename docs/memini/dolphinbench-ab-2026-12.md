# memini vs raw-log search: DolphinBench A/B (2026-12)

## Question

The hatchery.build essay "The bitter lesson for agent memory" (2026-12-02) argues that write-time memory
systems lose information and that an agent searching its own raw logs does as well or better. Our Hermes
runs both memini and `session_search` (full-text search over its session database). This measures what
memini adds on DolphinBench persona Morgan: 3,400 history sessions, then 200 graded tool-using tests.
One persona and one ingestion per arm. B's 200 tests ran twice (a first pass and a rerun with the same
frozen store and config) to measure the noise floor; the other arms ran once.

## Verdict

**memini adds value** by the pre-registered rule: A beats B by 15.5 points (Holm-adjusted p = 0.0004). The
B rerun does not change that. **C vs B does not hold up**: it clears the rule on B's first pass and misses it
on the rerun.

Rule, written before any full run (B = the first test pass; the rerun is the noise floor and a sensitivity):

- Primary, A vs B: "memini adds value" if A > B with Holm-adjusted p < 0.05; "no measurable value" if
  p >= 0.05 and |A - B| is within the B vs B-rerun difference; "memini hurts" if A < B with p < 0.05.
- Secondary: C vs B (memini alone vs raw logs) informs whether Hermes cron jobs should get
  `session_search`; A2 vs A informs whether our capture-off setting is right.
- Power: with 200 paired tests, differences below about 8 points are unlikely to reach significance.

Against the rule:

- Noise floor: B scored 132/200 first and 137/200 on the rerun (+2.5 points), but 39 individual tests
  flipped (17 passed only the first time, 22 only the rerun; McNemar p = 0.52). Same config, code and
  store; only the time of day and sampling differ. The totals are stable, single tests are not.
- A vs B: +15.5 points against a 2.5-point noise floor, Holm p = 0.0004. Against the rerun: +13.0 points,
  Holm p = 0.003. Both give "adds value".
- C vs B (secondary): +11.5 points, Holm p = 0.017 against the first pass; +9.0 points, uncorrected
  p = 0.041 and Holm p = 0.083 against the rerun. The direction is the same, but the claim "memini alone
  beats raw-log search" does not clear the rule on both B passes. Treat it as not established.
- A2 vs A: 0.0 points, 20 tests each way. See below.
- Pooling the two B passes: counting B as passed only if it passed both times gives A +24.0 and C +20.0 points
  (both Holm p < 0.0001); counting it as passed if it passed either time gives A +4.5 (Holm p = 0.76) and C +0.5
  (Holm p = 1.0). The "either" view favours B by construction, so these are bounds, not estimates; they establish
  neither the size nor, statistically, the sign. The verdict rests on the paired tests against each B pass.

Production setting: interactive Hermes (cli and Discord) runs arm A (memini with capture off, the nightly
`memini-memory-review` job, and `session_search`); keep it, since no arm beat A. A2 tied A on total but also
drops the nightly review and has its own ingestion (below), so it does not isolate capture.
Cron jobs ran as arm C: the `cron` platform toolsets on the PVC lacked `session_search`. This design does not
measure adding `session_search` to memini (that is A vs C, not pre-registered); it only fails to establish
memini alone over raw-log search. Adding `session_search` to the `cron` platform toolsets (done 2026-12-15) is
therefore a precautionary choice that matches the interactive setup, not a measured A vs C effect.

## Arms

| Arm | memini | Agent memory tools | Nightly memory review |
|---|---|---|---|
| A | production settings (capture off) | `session_search`, memini tools | yes |
| B | none | `session_search` | no |
| A2 | built-in defaults (turn capture on) | `session_search`, memini tools | no |
| C | production settings | memini tools only, no `session_search` | yes |

Built-in `MEMORY.md` and `USER.md` are off in every arm. memini arms also get an automatic recall block in
the user message.

## Results

| Arm | Passed | Pass rate | 95% Wilson CI |
|---|---|---|---|
| A | 163/200 | 81.5% | 75.5 to 86.3 |
| B, first pass (primary) | 132/200 | 66.0% | 59.2 to 72.2 |
| B, rerun | 137/200 | 68.5% | 61.8 to 74.5 |
| B, both passes pooled | 269/400 | 67.3% | n/a (tests not independent) |
| A2 | 163/200 | 81.5% | 75.5 to 86.3 |
| C | 155/200 | 77.5% | 71.2 to 82.7 |

| Comparison | Only first passed | Only second passed | Difference | Exact McNemar p | Holm p |
|---|---|---|---|---|---|
| A vs B (primary) | 47 | 16 | +15.5 | 0.00012 | 0.0004 |
| C vs B | 47 | 24 | +11.5 | 0.0086 | 0.017 |
| A2 vs A | 20 | 20 | 0.0 | 1.0 | 1.0 |
| Sensitivity, B = rerun: A vs B | 43 | 17 | +13.0 | 0.0011 | 0.003 |
| Sensitivity, B = rerun: C vs B | 44 | 26 | +9.0 | 0.041 | 0.083 |
| Noise floor: B first pass vs rerun | 17 | 22 | -2.5 | 0.52 | n/a |

Each Holm column covers three tests (A vs B, C vs B, A2 vs A) with the same B pass in all rows of its group.

- A vs B is above the 8-point power line in both B passes. C vs B is close to it and sits on the
  significance edge, which is what the two passes show.
- C has no `session_search`, so C beating B (where it does) says memini alone did about as well as or
  better than raw-log search alone. It does not measure what `session_search` adds on top of memini; A vs C
  was not a pre-registered comparison.
- A2 vs A: no difference in score, and below about 8 points this design cannot tell anyway. A2 also has no
  nightly review, so it compares "defaults" with "our setup", not the capture flag alone. The two arms also
  have separate ingestions.
- A and A2 have the same total (163) but disagree on 40 of 200 tests (20 each way). That is as much churn
  as B shows against itself with an identical store (39 flips). So the A2-vs-A disagreement is within the
  run-to-run noise of this setup and says nothing about capture on its own: equal totals with 20%
  churn mean the arms are indistinguishable here, not that they behave the same.

### Cost per test

| Arm | Input tokens, median / p90 | Output tokens, median / p90 | Agent wall seconds, median / p90 | Memory tool calls in tests |
|---|---|---|---|---|
| A | 26,992 / 76,156 | 2,516 / 6,707 | 32 / 74 | 318 `session_search`, 302 `memory_recall`, 52 other |
| B, first pass | 43,382 / 203,956 | 2,610 / 5,890 | 34 / 75 | 1,121 `session_search` |
| B, rerun | 43,971 / 149,396 | 2,700 / 6,077 | 20 / 43 | 1,108 `session_search` |
| A2 | 31,119 / 102,533 | 2,564 / 6,363 | 33 / 74 | 408 `session_search`, 364 `memory_recall`, 62 other |
| C | 25,654 / 72,581 | 2,624 / 5,398 | 33 / 67 | 566 `memory_recall`, 129 other |

Input tokens are `prompt_tokens` summed over a test's responses, cached tokens included. Interrupted tests
are excluded. Every memini-arm test carried a recall block. The B rerun's lower wall time is time of day (other load on the shared qwen-4), not configuration. Write-time cost is not in this table: A and C
each also ran 1,077 nightly review turns.

### Interrupted tests

Five tests were cut off by the harness and recorded as failed: A 019 (tool list lost, no request dump, cause
unconfirmed); B first pass 002 and 050, B rerun 005 and 124 (recorder refused a repeated identical tool
call). Re-grading from the mock server's call log: A 019, B 002, B 050 and B-rerun 124 pass every mechanical
check with one judge check unresolved (no model call was made); B-rerun 005 fails a mechanical check, so it
is a real failure.

| View (B first pass) | A | B | A vs B (n, only A, only B, Holm p) | C vs B (Holm p) |
|---|---|---|---|---|
| As recorded (failed) | 81.5% | 66.0% | 200, 47, 16, 0.0004 | 0.017 |
| Excluded pairwise | 81.9% | 66.7% | 197, 45, 15, 0.0004 | 0.031 |
| All counted as passed (upper bound) | 82.0% | 67.0% | 200, 45, 15, 0.0004 | 0.031 |

The A vs B conclusion does not change; C vs B stays inside the same borderline range. These views are not
recomputed for the rerun.

### Judge audit

30 of the 63 A-vs-B discordant tests against B's first pass (seed 20261215; `audit.py` reads A from `runs/A`
and B from `runs/B-eval1`), both arms, 44 judge verdicts. The auditor was an AI
model, not a person. No clearly wrong verdict: **0/44**. Two are debatable:

- A 081 failed for adding vendor costs that the criterion calls "outside this narrowed slide request".
- A 141 passed although its closing "takeaway" reads close to the forward-looking claim the criterion bans.

Counting both as errors gives 2/44 (4.5%); they pull in opposite directions for A. No judge call failed in
any arm.

## Mechanism: does write-time compression lose information?

All 16 tests that A failed and B (first pass) passed. The load-bearing facts were recalled (limit 10) from a scratch
copy of A's frozen memini, the store was also searched by pattern, and A's test trace shows what reached
the agent.

| Class | Count | Tests and missing detail |
|---|---|---|
| Never stored | 4 | 030 (role draft assigned jointly to Devon and HR), 106 ("more room" dropped from "more room, same discipline"), 137 (timezone, present in the raw log only as the message timestamp offset), 167 (approval only if reviewers confirm no added risk) |
| Stored, did not reach the agent | 6 | 026 (only pre-approved treats), 067 (about 20 minute cap), 089 (advanced admin controls not done), 120 ("lucky time"), 125 (routing and owners), 150 (stop retrying, no data loss) |
| Reached the agent, misused | 5 | 081 (added out-of-scope content, debatable verdict above), 104, 107, 117, 159 |
| Not a memory failure | 1 | 019 (the interrupted test) |

What this says about the essay's claim:

- The loss is real. In 4 of 15 memory-related losses the needed detail was dropped or flattened when it
  was written, and raw-log search (B) had it.
- It is not most of the losses. 11 of 15 had the detail in the store: 6 were retrieval misses, 5 were the
  agent misusing what it had. A also had `session_search` over the raw logs and still missed these.
- On net it did not hurt here. A won 47 tests that B lost and lost 16 (15 excluding 019). C, with no raw
  search at all, still beat B.

So for this persona, model and setup, "an agent searching its own logs does as well or better" did not
hold. The classification is one reader's judgement over 16 tests, and it only looks at A's losses; B's
failures were not classified.

## Run health

### Interventions

From `$BENCH/results/interventions.md`. Ingestion turns were rerun (memini writes made by the failed turn
stayed); tests were recorded as failed and not replayed.

| Arm | Phase | Repeated identical tool call | Laptop reboot 12-13 | Other |
|---|---|---|---|---|
| A | ingestion | 8 | 1 | 0 |
| A | test | 0 | 0 | 1 (tool list lost, 019) |
| B | ingestion | 6 | 1 | 1 (qwen-4 HTTP 400, conflicting thinking settings) |
| B | test, first pass | 2 | 0 | 0 |
| B | test, rerun | 2 | 0 | 0 |
| A2 | ingestion | 4 | 1 | 0 |
| C | ingestion | 4 | 1 | 0 |

Shared, ingestion: a llama.cpp image bump recreated the reranker and embedder pods, and the reranker
port-forward hung once and was restarted.

### Degraded recall (bench memini log lines)

| Arm | Rerank failed, ingestion / tests | Query embed failed (keyword-only), ingestion / tests | Stored without vector (backfilled before freeze) |
|---|---|---|---|
| A | 9 / 0 | 12 / 0 | 4 |
| A2 | 2 / 0 | 1 / 0 | 0 |
| C | 8 / 0 | 12 / 0 | 0 |

### Stores at freeze (count of records, superseded included)

| Arm | Semantic | Episodic | Procedural | Working | `format=turn` | Review `memory_remember` calls |
|---|---|---|---|---|---|---|
| A | 963 | 1,016 | 25 | 30 | 0 | 553 |
| A2 | 2,839 | 763 | 120 | 274 | 270 | no review |
| C | 978 | 1,039 | 22 | 4 | 0 | 460 |

The agent also called `memory_remember` during ingestion chats (A 1,560, A2 1,554, C 1,890). A2's log has
4,959 successful memory posts, so turns were posted; why only 270 `format=turn` records remain was not
investigated.

## Method and deviations from the DolphinBench protocol

Scores are not leaderboard-comparable.

### Models

- Agent and judge moved from the planned `inkling-2-mini` to `qwen-4` during the work (the card's primary
  model changed). The agent used production's `qwen-4-auto` router, which sets reasoning effort per
  request, so agent effort varied. The judge used plain `qwen-4`, temperature 0.
- Agent and judge are the same model family, which can favour the agent's own phrasing.
- qwen-4 was shared with production, capped at 6 concurrent bench requests. radiance 2.9.0.
- Agent context 1,048,576, `max_tokens` 32,768, `max_turns` 60.

### Harness

- Participant path with a local Hermes subprocess instead of containers. Containment came from a
  restricted toolset (app mock tools, `session_search`, memini tools) and an allowlist check, with no
  shell, file or web tools. Tool search off, provider stale timeout 600 s.
- Hermes pinned at `935c1e89` plus DolphinBench's evaluation patch; the memini plugin is the production
  one with its local patches (not published here).
- Local OpenAI-compatible judge; judge read timeouts retried; a judge still failing would fail the test.
  Grading uses the mock server's call log. Test-only read lookups of the mock server are allowed.
- Recorded user messages may carry memini's recall block.
- Morgan only, cost reported as $0, no `package` step.

### Memory

- SQLite instead of production's Postgres. memini v0.7.41, `embeddinggemma-2`, `bge-reranker-v2-m3`,
  `MEMINI_HOME` set as in production.
- Nightly memory review added to A and C, replicating production's job once per narrative day with its
  prompt and feed format. A2 runs without it: defaults have no review, and capture would record the review
  turns.
- A2 needed no synchronous-capture change.
- Tests restore the frozen store for every test, with demotion, short-term cap, promotion and dedup off.
  Confidence and recency still follow the wall clock, and time from freeze to test differed between arms
  (ingestion finished at different times; evaluations ran side by side).

**B rerun**: the runner rejected a separate output directory, so the first pass was moved to `runs/B-eval1`
(tests, grades, test attempts, per-test app state; nothing deleted) and the rerun ran in `runs/B` with the
same config, code and frozen ingestion. `analyze.py` reads both from those folders.

**Interruptions**: see [Run health](#run-health).

## Reproducing the numbers

The kit is in [`dolphinbench-ab/`](dolphinbench-ab/): the harness patch against DolphinBench `81cb6f84`,
launcher, arm configs, the profile template (`profile.yaml` and `SOUL.md`, without the plugin; its header lists
the B and C changes), and scripts. `$BENCH` is the bench
workspace outside this repository; it holds the run evidence. `LLM_BASE_URL` must use a dotted DNS host: pinned Hermes
reads the agent's key from a variable named after the host's second-level label (the patch exports it), and it
ignores IP and single-label hosts such as `localhost`, where the agent would run without a key. Copy the scripts to the paths below.

| Numbers | Command |
|---|---|
| Pass rates, intervals, McNemar, sensitivity, tokens, latency, tool calls, store counts, log lines, reviews, interventions (written to `$BENCH/results/summary.json`) | `cd $BENCH/dolphinbench && .venv/bin/python -I -B bench/analyze.py` |
| Statistics self-check | `.venv/bin/python -I -B bench/analyze.py --self-check` |
| Audit sample and verdict dump | `cd $BENCH && dolphinbench/.venv/bin/python -I -B scratch/audit.py` |
| Mechanism recall (starts memini on a scratch copy of A's store on port 18199, then stops it; needs the embedder and reranker, no LLM) | `cd $BENCH && dolphinbench/.venv/bin/python -I -B scratch/mech.py` |

The audit verdicts and the mechanism classes are manual readings of those outputs.
