# AGENTS.md

## Overview

GitOps-based Kubernetes cluster on Talos Linux with FluxCD reconciliation. Make changes through this repository; avoid direct cluster edits.

**Structure:** `kubernetes/` (manifests), `talos/` (machine configuration), `docs/` (runbooks), `.agents/` (task-specific guidance). Tool versions are pinned in `.mise.toml`.

## Required workflow

- Before any work, verify the branch and worktree, run `git status`, then `git pull --ff-only && git status`. Never assume the branch is current.
- Preserve unrelated changes and follow existing patterns; keep changes small and focused.
- When a change renames or alters a value, name, label or behavior, grep for the old one and update every comment, doc, alert and selector that still cites it.
- Take versions, SHAs and config fields from upstream (release, registry, chart values, CRD schema), never from memory.
- Validate the changed scope before declaring work complete or committing; follow the nearest scoped `AGENTS.md` and [common operations](.agents/common-operations.md).
- Shell scripts use `set -euo pipefail` and must pass `shuck check` on every touched `*.sh` (`bash .agents/skills/pr-review/scripts/validate-pr.sh` covers this).
- Use Conventional Commit titles, for example `feat(scope): description`.

## Load context on demand

- [Learned preferences](.agents/learned-preferences.md): tool selection, ToolHive workflow, reversions, resources, and confidence
- [Learned workspace](.agents/learned-workspace.md): cluster-specific Kubernetes, ToolHive, database, storage, and Talos facts
- [Common operations](.agents/common-operations.md): validation, app operations and SOPS
- [Skill catalog](.agents/skills/): add-app-to-cluster, backup-restore, debug-cluster, git-worktree-isolation, handoff, k8s-at-home-research, kritika-tuning, pr-review, prometheus-cluster-health, rook-ceph-upgrade — one `SKILL.md` per directory
- [Pocket ID](docs/pocket-id.md): login for new browser-UI apps
- [Useful commands](docs/useful_commands.md): flux/just/talos command reference and app-specific runbooks
- [Drives](docs/drives.md): drive inventory, PLP/write-cache policy, control-1 zvol chain, smartctl on Talos and TrueNAS
- [LLM hosting](docs/llm-hosting/): [radiance 1.x record](docs/llm-hosting/radiance-2026-11.md) (qwen-3.8, RULER baseline, alerts and rolls), [local models](docs/llm-hosting/local-models-2026-12.md) (qwen-4, the primary model since 2026-12-04, muse-1.5 on demand, Mistral 5 Nano tested and left out: scores, config, gates, rollback), [microBenchmark](docs/llm-hosting/microbenchmark-2026-12.md) (Radiance 2.13, six models seed 42, seed-43 repeat, KTQ candidate results and open follow-ups), [alt engines](docs/llm-hosting/alt-engines-2026-11.md) (vllm-sly-radiance and saber-engine evaluations, both rejected), vLLM-era tuning constraints and benchmark history for `kubernetes/apps/ai/`; records pruned on 2026-10-09 (plans, SGLang/engine/cutover records, fp8-era tuning log and nightly benches) are in git at `6f1c0b4c7`, and those pruned on 2026-11-06 (spec-decode, UltraQuant, TTFT and torch 2.13 records, the UltraQuant and Triton harnesses, the `n009` quality baseline) at `db102e988`, from before the prune

Read only references whose trigger keywords match the task. The learned files are authoritative and maintained by continual learning.

## Safety and permissions (three-tier)

- **Always:** Read-only inspection and local validation, formatting, or linting.
- **Ask first:** Git push (always ask before any push), push to main, force push, merging any PR (explicit approval for that specific PR, after re-checking unresolved review threads and current-head Kritika — CI green alone is not approval), applying to live cluster (`just reconcile`, `flux reconcile`, `just talos apply-node`), decrypting/editing SOPS secrets, deleting resources.
- **Never:** Commit secrets or age.key (no exceptions).
