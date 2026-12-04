# Reranker: CPU vs iGPU (Vulkan)

Decision record: on 2026-10-06 `bge-reranker-v2-m3` stayed on the iGPU. CPU scored the same but ran
2.5-3.2x slower, 8.4 s p50 at 12 docs x 1024 chars, past memini's rerank timeout (8 s then). Since
2026-11-15 it runs on the RTX 2070 (below).

## RTX 2070 and candidate rerankers, 2026-11-15

Throwaway pod on the 2070, llama.cpp b12407 `server-cuda` (CUDA 12.8; the shipped image is now `server-cuda13`), ctx 2048, `-fa on`, serial calls of
1024-char docs built from the codingagent_v1 items. Recall: memini `cmd/bench` at v0.7.39 on
codingagent_v1 (166 questions), embeddinggemma-2 on the same card, `-rerank-max-doc-chars 1024`
(`bench -suite file -data bench/data/codingagent_v1.json -k 3 -rerank-url ... -llm-rerank-pool N`).

| Reranker | VRAM MiB | p95 10 docs | p95 15 docs | R@1 / R@3 pool 4 | R@1 / R@3 pool 12 |
| --- | --- | --- | --- | --- | --- |
| bge-reranker-v2-m3 Q8_0 | 510 | 0.30 s | 0.44 s | 65.1% / 88.0% | 64.5% / 88.0% |
| Qwen3-Reranker-0.6B Q8_0 (ggml-org) | 1060 | 0.31 s | 0.46 s | 59.6% / 87.3% | 59.6% / 86.7% |
| gte-reranker-modernbert-base Q8_0 (jolleyboy) | 290 | 0.13 s | 0.19 s | 60.8% / 88.0% | 60.8% / 87.3% |

Unranked fused order: 58.4% / 86.1%. bge reproduces its 2026-10-15 iGPU numbers exactly. Neither
candidate beats bge (the switch needed R@3 at least 1 point higher), so bge stays: Qwen3-Reranker's
published code-retrieval lead does not show on this set. On the 2070 bge needs 0.39 s for 15 docs
(0.97 s p95 beside a concurrent embedder load) against ~5 s for 12 on the iGPU.
