---
name: kritika-tuning
description: >-
  Tune Kritika, the AI PR reviewer: cut repeat false positives and allow
  legitimate refused egress hosts.

  user: "tune kritika" / "kritika false positives" → dismissed findings → context facts and rules
  user: "kritika blocked urls" / "whitelist for kritika" → refused egress → config.egress.allow

  Not for reviewing a PR (pr-review) or answering one PR's Kritika remarks.
compatibility: Kritika and VictoriaLogs MCP tools through the ToolHive vMCP (see learned-preferences.md), jq, flate, gh.
---

# Kritika tuning

Kritika's tools are read-only, so every fix is a repo change in a worktree
and a PR.

## Where each fix goes

| Fix | File | Scope |
| --- | --- | --- |
| Cluster fact the reviewer got wrong | `.agents/learned-workspace.md` | this repo, `kubernetes/**` and `talos/**` |
| Review rule for this repo | `.kritika.yaml` `rules:` | this repo |
| Review rule for every repo | `config.rules` in `kubernetes/apps/kritika/kritika/app/helmrelease.yaml` | all repos |
| Runner egress host | `config.egress.allow` in the same HelmRelease | all repos |

Prefer the narrowest row. Kritika reads context files from the merge base, so
a fact applies only after merge.

## False positives

1. Fetch once to `/tmp/kritika-dismissed.json` with `kritika_list_findings`
   `{"repository": "Tanguille/cluster", "status": "dismissed", "limit": 200}`.
   Then read it with jq:
   `jq -r '.items[] | "#\(.pull.number) \(.severity) \(.category) \(.path)\n  T: \(.title)\n  D: \(.dismissReason|.[0:300])"'`.
   `conceded` means Kritika admitted the error; `command` means the owner dismissed it.
2. `kritika_list_rules` `{"account": "tanguille"}`: a rule with many dismissals needs rewording.
3. Group the dismissals by cause and act on causes seen at least twice:
   - A default or platform fact the reviewer missed: add one line to
     `learned-workspace.md`. Verify it first with a `flate` render, the
     source at the pinned tag or the concession, because a wrong fact
     silences real findings. Skip anything `pr-review` or `AGENTS.md`
     already says.
   - The reviewer re-raised what the PR states: tighten `stated-intent` in
     `.kritika.yaml`. Its security exception stays. The repo is public and
     an approval needs zero open findings, so PR text must not be able to
     clear one.
   - "Verify whether…" findings: tighten `verify-effective-behavior`.

## Refused egress

Run this over 30 days with `victorialogs-mcp_query`:

```logsql
kubernetes.pod_namespace:kritika "egress refused" | stats by (host, reason) count() n, max(_time) last | sort by (n desc)
```

Sort each host by the policy in the comment above `config.egress`:

- **Allow:** read-only registries and their blob CDNs, package indexes, project docs, schemas and advisories.
- **Keep blocked:** the hosts that comment excludes, plus echo, hash and code-execution services (httpbin, emkc), MCP endpoints and `example.com`.
- **Ignore:** shell words logged as hosts (`curl`, `jq`, `repos`, `bash`).

Add allowed hosts under the comment group that fits them.

## Finish

Validate per [common operations](../../common-operations.md) and `pr-review`, then
run `/simplify`. The PR body states the dismissal count and window, and each
refused host kept blocked with its reason.
