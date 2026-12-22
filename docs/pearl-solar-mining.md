# Pearl solar mining on the 2070

`web3/pearl-miner` runs a CUDA Pearl (PRL) miner on the control-1 RTX 2070 only when there is solar
surplus or the tech cave is cold. It is a Deployment at 0 replicas; a KEDA ScaledObject (`kubernetes/apps/web3/pearl-miner/app/scaledobject.yaml`)
raises it to 1. Pearl outranks xmrig: the gate counts running xmrig draw as available, and xmrig sheds
once the miner's draw shows on the meter. On UPS load xmrig stops first (80 %, Pearl at 85 %).
Pool `fr.pearl.herominers.com:1200`, worker `cluster-2070`, payout address in `pearl-miner-secret`. The image is a pinned build of
the `Tanguille/CPPminer` fork, see [constant-64 mode](#rtx-2070-constant-64-mode). Upstream's `main` and `vX.Y` tags lack the
tensor-core kernels: 13 vs 46 TMAC/s on the 2070.

## Gate

One query returning 0 or 1, evaluated every 30 s, keyed on the running replica count so start and
keep levels differ. A pod that cannot be scheduled counts as not running. A missing series gives 0, and a
scaler error falls back to 0 replicas.

| factor | start | keep |
| --- | --- | --- |
| surplus (15 m net export, miner and xmrig draw added back), or | 200 W | 100 W |
| tech cave temperature, 15 m average | under 20 C | under 20 C |
| UPS load max, 5 m | under 65 % (85 % stop minus its ~15 point step and a margin) | under 85 % |
| 2070 free VRAM | 1776 MiB | 96 MiB |
| 2070 temperature | under 80 C | under 80 C |
| R9700 junction, 5 m max | under 85 C | under 90 C |
| control-1 guard (`xmrig_guard_safe`) | safe and under 120 s old | same |
| control-1 memory | 64Mi request fits, 2Gi `MemAvailable` | same |

With Flash fully on the GPU, the board had 1787 MiB free with Pearl paused. Starting requires room
for Pearl’s measured 1668 MiB allocation plus the 96 MiB keep threshold and 12 MiB of margin.
That leaves an estimated 119 MiB while mining, only 23 MiB above the keep threshold.

DCGM is disabled in the cluster, so the gate uses `nvidia_smi_*`. A cold room replaces only the
surplus test (the heat is wanted, so grid power is fine); every other factor still applies, and a
missing room sensor counts as warm. The threshold follows the tech cave heater setpoint in Home Assistant
(20 C since 2026-12-01, was 18 C). The room was under 20 C 81 % of the time over the 30 days to
2026-12-01 (36 % under 18 C).

## Preemption

The 2070 has 5 `nvidia.com/gpu` slots. The model servers take one each and the miner takes two, so the card
is full while mining. Any pod with a priority above -1000 that asks for one or two slots makes the scheduler
evict the miner; the model servers (10000) stay. The miner waits as Pending until the slots are free again, or
goes back to 0 replicas if the start levels no longer hold.
Slots count pods, not VRAM: a pod that needs more than the miner's 1.6 GiB still has to fit beside the models.
Nextcloud's recognize takes one slot while it tags photos, so it evicts the miner too.

The gpu-operator does not reload a changed slot count:
`kubectl -n gpu-operator rollout restart daemonset/nvidia-device-plugin-daemonset`.

## Expected behaviour

Measured offline on the 2070 with `--mock`: 44 to 47 TH/s at about 168 W, 70 C, 1.6 GiB VRAM.
Mining raised the former D3-nano model’s latency from about 75 ms to 175 ms. See the
[Flash v1.3 measurements](nvidia-gpu-control-1.md#decider-flash-v13-2026-11-23) for the current setup. A 14-day replay of the
surplus-only gate (2026-11-05 to 2026-11-18, 30 s steps) opens about 0.33 h/day with 19 starts and 7
cycles in one window, so it can flap. The replay predates Pearl-first priority (it still reserved
xmrig slots) and the cold-room path, which adds up to the
81 % of the time the room is under 20 C (still capped by the UPS start rule); its 15 m average
crossed 20 C 45 times in those 30 days. Power alone allows about 1.4 h/day; the UPS start rule is the binding
constraint. Add a minimum off time if the trial shows flapping. The UPS rating (750 W) is an
assumption. xmrig gives way whenever the miner runs, and the R9700 balanced profile
(`amdgpu-undervolt`) loses time while the miner runs. Revenue is unmeasured.

## Alerts

`PearlMinerEnforcementBypassed` fires when the miner runs while a safety factor is unmet.
`PearlMinerGpuHot` fires above 85 C. `TechCaveSensorAbsent` fires when the room sensor has been
missing for 30 min, since the gate then reads the room as warm. The egress policy `pearl-miner-egress` allows kube-dns and the
public internet only (private ranges excluded, so no LAN), so a compromised miner cannot reach other `web3` pods.

## Stop everything

Flux drops a manually added annotation on its next reconcile, so suspend the Kustomization first.

```sh
flux suspend kustomization pearl-miner -n web3
kubectl -n web3 annotate scaledobject pearl-miner autoscaling.keda.sh/paused-replicas=0 --overwrite
# resume
kubectl -n web3 annotate scaledobject pearl-miner autoscaling.keda.sh/paused-replicas-
flux resume kustomization pearl-miner -n web3
```

To remove it for good, revert the commit; Flux prunes it.

## RTX 2070 constant-64 mode

The normal deployment uses the pinned [SM75 image](https://github.com/Tanguille/CPPminer/actions/runs/45275354432)
with `CP_CUDA_CONST64=1`. It retains upstream fee handling and the existing KEDA safety
gates. Confirm `sm_75 -> packed` and `constant-64 job B cached` in the pod log; a share
is accepted only after a successful pool submit response.

In a single same-image 90-second comparison, constant-64 measured 0.33282 TMAC/J
versus 0.32771 for zero-B (+1.56%). Sparse power samples and differing scan coverage
make this an exploratory result, not a proven efficiency gain. Constant-64 produced
three locally verified cert-v3 proofs in that window; neither leg recorded a pool
acceptance. An earlier constant-64 canary recorded one verified proof and one pool
acceptance. Monitor pool acceptance, GPU tenants, temperatures and the existing alerts.
