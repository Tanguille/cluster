#!/usr/bin/env python3
"""Wall-clock decode rate after the first token, valid under speculative decoding.

PROMPT_FILE feeds a real prompt instead of the synthetic corpus, for measuring
n-gram/prompt-lookup on traffic-shaped input. A salt line is prepended so reps
cannot serve from the prefix cache.

Usage: walltime.py PORT MODEL [PROMPT_TOKENS] [REPS] [PROMPT_FILE] [GEN]
"""
import sys, time, statistics as st

from _metrics import wait_idle
from prodshape import WORDS, stream

PORT, MODEL = int(sys.argv[1]), sys.argv[2]
PROMPT_TOKENS = int(sys.argv[3]) if len(sys.argv) > 3 else 4000
REPS = int(sys.argv[4]) if len(sys.argv) > 4 else 4
PROMPT_FILE = sys.argv[5] if len(sys.argv) > 5 else None
GEN = int(sys.argv[6]) if len(sys.argv) > 6 else 512
FILE_TEXT = open(PROMPT_FILE).read() if PROMPT_FILE else None


def make_prompt(salt):
    if FILE_TEXT is not None:
        return f"Session {salt} unique run identifier.\n{FILE_TEXT}"
    parts = [f"Session {salt} unique run identifier. Technical corpus follows.\n"]
    rnd = 0
    for i in range(PROMPT_TOKENS):
        rnd = (rnd * 1103515245 + 12345 + i) & 0x7FFFFFFF
        parts.append(WORDS[rnd % len(WORDS)])
        if i % 18 == 17:
            parts.append(".\n")
    parts.append("\n\nSummarize the corpus above in one sentence.")
    return " ".join(parts)


print(f"{'rep':>4} {'TTFT s':>8} {'decode s':>9} {'toks':>6} {'tok/s':>8}", flush=True)
rates = []
for r in range(REPS):
    if not wait_idle(PORT).idle:
        print(f"{r + 1:>4}  SKIPPED -- engine not idle, would contaminate", flush=True)
        continue
    rec = stream(f"http://127.0.0.1:{PORT}", MODEL, make_prompt(f"{time.time_ns()}-r{r}"), GEN, 1800)
    if rec.get("err"):
        raise SystemExit(rec["err"])
    n, ttft = rec["gen"], rec["ttft"] or 0
    decode_s = rec["done"] - rec["t0"] - ttft
    rate = (n - 1) / decode_s if decode_s > 0 and n else 0
    if rate:
        rates.append(rate)
    print(f"{r + 1:>4} {ttft:>8.2f} {decode_s:>9.2f} {n:>6} {rate:>8.2f}", flush=True)

if not rates:
    raise SystemExit("no clean reps -- engine never went idle, nothing measured")
print(f"\nn={len(rates)} clean   median wall-clock decode tok/s: "
      f"{st.median(rates):.2f}", flush=True)
