# Effort routing for `qwen-4-auto` and `muse-1.5-auto`

[`qwen-4-auto.yaml`](../../kubernetes/apps/ai/agentgateway/app/models/qwen-4-auto.yaml), the primary model's route since
2026-12-04, is a virtual model whose `callout` (agentgateway v1.7) asks Perplexity Decider Flash v1.3 a `choice` question
(low, medium or xhigh) at llama.cpp's `/v1/systemone`. A `low` below 0.95 counts as `medium`. A surer `low` becomes `none`,
and stays `low` for requests with tools. Every request goes to `qwen-4`; the effort is merged into the client's
`chat_template_kwargs`, since radiance lets the kwargs win over a top-level `reasoning_effort`. The Qwen4 template takes only
`xhigh`, `high`, `low` and `off`: the engine maps `medium` to `high` (`reasoning-effort-map`) and turns `none` into thinking off.

Flash answers with per-option probabilities in one forward pass instead of generating text. The decision reads the first user
message, minus Hermes's appended `<memory-context>` block (a message sent as a list of parts counts its `text` parts, joined
by newlines; since 2026-12-12, checked against agentgateway 1.8.1's CEL crates), and is cached on it for 24 hours, so a
conversation keeps one effort and the model's prefix cache stays warm. If the callout fails, plain `qwen-4` answers with the
client's effort.

[`muse-1.5-auto.yaml`](../../kubernetes/apps/ai/agentgateway/app/models/muse-1.5-auto.yaml) is the same callout sent to
`muse-1.5`, with no `none` pick since Muse always thinks; its template takes `medium` as is.

The gateway access log records each request's effort, before the engine's `reasoning-effort-map`, as
`gen_ai.request.reasoning_effort`. Only the models listener's line carries the pick (the http listener's shows the
client's effort): in VictoriaLogs, `"agw.ai.original_model=qwen-4-auto"` with
`| extract "reasoning_effort=<e> " | stats by (e) count()` gives the split.

Written for qwen-3.8 (its former `-fast` split and the measurements below are qwen-3.8's).

The Kubernetes Service is `decision`. See the
[2070 Flash benchmark](../nvidia-gpu-control-1.md#decider-flash-v13-2026-11-23) for decision quality and latency.

The 0.95 gate was measured on D3-nano. Its comparisons with D3-mini, Qwen2B and other decision models are in git at `14bceef0b5`.

## Qwen 3.8 tool-loop measurements, 2026-11-03

A Hermes thread reporting a broken integration repeated `execute_code` with no reasoning until the guardrail
stopped it: 167 of 167 Hermes streaming requests that evening had zero reasoning tokens. The first message fixes the
effort, and D3 puts such reports at `low`. On the live criteria, greetings, facts and conversions score 0.97 or more,
simple tasks ("restart jellyfin", "check the ceph status") about 0.94, and problem reports ("kritika seems stuck",
"Kritika is not reviewing Renovate PRs in mesh-organiser") 0.64-0.86.

Kev-4B (4B, same API) was another candidate for this callout.
