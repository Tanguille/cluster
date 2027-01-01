# Cluster

<div align="center">

**GitOps** with Flux · **Self-hosted by design**

<br/>

[![Talos](https://kromgo.tanguille.site/badges/talos_version)](https://talos.dev)&nbsp;&nbsp;
[![Kubernetes](https://kromgo.tanguille.site/badges/kubernetes_version)](https://kubernetes.io)&nbsp;&nbsp;
[![Flux](https://kromgo.tanguille.site/badges/flux_version)](https://fluxcd.io)&nbsp;&nbsp;

<br/>

[![Age](https://kromgo.tanguille.site/badges/cluster_birth_age)](https://github.com/home-operations/kromgo)&nbsp;&nbsp;
[![Uptime](https://kromgo.tanguille.site/badges/cluster_uptime_age)](https://github.com/home-operations/kromgo)&nbsp;&nbsp;
[![Nodes](https://kromgo.tanguille.site/badges/cluster_node_count)](https://github.com/home-operations/kromgo)&nbsp;&nbsp;
[![Pods](https://kromgo.tanguille.site/badges/cluster_pod_count)](https://github.com/home-operations/kromgo)&nbsp;&nbsp;
[![CPU](https://kromgo.tanguille.site/badges/cluster_cpu_usage)](https://github.com/home-operations/kromgo)&nbsp;&nbsp;
[![Memory](https://kromgo.tanguille.site/badges/cluster_memory_usage)](https://github.com/home-operations/kromgo)&nbsp;&nbsp;
[![Alerts](https://kromgo.tanguille.site/badges/cluster_alert_count)](https://github.com/home-operations/kromgo)

<br/>

[![Self-hosted LLM tokens](https://kromgo.tanguille.site/badges/llm_tokens_30d)](docs/llm-hosting/radiance-2026-11.md)&nbsp;&nbsp;
[![Backups](https://kromgo.tanguille.site/badges/backup_snapshots_30d)](docs/kopiur-restore.md)&nbsp;&nbsp;
[![Ceph](https://kromgo.tanguille.site/badges/ceph_health)](docs/storage_benchmarks.md)

</div>

---

## 📖 Overview

This is my live configuration for a 3-node Talos Linux cluster. Every change lands in Git first;
Flux reconciles the cluster from there, and Renovate keeps images and charts current via PRs.

The repo is GitOps-strict: applications are declared as `HelmRelease`
resources, all secrets live in SOPS-encrypted manifests.

The cluster is operated by me; agents are tools in that loop. I make
use of agentic workflows: agent-authored PRs, automated review and
skill-driven operations, nothing goes live without me deciding it should.

---

## 🗺️ Architecture

```mermaid
flowchart LR
    Tanguille[👤 Operator] -->|git push| Repo[(📦 GitHub)]
    Renovate[🤖 Renovate] -.->|automated PRs| Repo
    Repo -->|reconciles| Flux[⚙️ Flux]
    Flux -->|deploys| Cluster[☸️ Kubernetes on Talos<br/>3 nodes]

    Cluster --> Ceph[(🪨 Rook Ceph<br/>block + filesystem · default durable)]
    Cluster --> OEP[(🐂 OpenEBS Hostpath<br/>best-effort low latency tier)]

    Cluster --> KB[(💾 kopiur / Kopia<br/>per-app PV snapshots)]
```

Storage classes are picked per workload by durability requirement: Ceph for
anything that must survive node loss, OpenEBS Hostpath for throwaway state
or replicated data where performance is critical (e.g. postgres).

---

## 🧰 Stack at a glance

| Layer           | Tool                           | Role                                     |
|-----------------|--------------------------------|------------------------------------------|
| **OS**          | Talos Linux                    | Immutable control-plane + worker OS      |
| **Kubernetes**  | v1.x (see badges)              | 3 nodes, all control-plane + worker      |
| **GitOps**      | Flux 2                         | Declarative cluster reconciliation       |
| **Automation**  | Renovate + GitHub Actions      | Dependency PRs, lint, scans              |
| **CNI**         | Cilium (eBPF)                  | Networking, network policies, LoadBalancer |
| **Ingress**     | Envoy Gateway + k8s-gateway    | L7 gateway / HTTPRoute                   |
| **Tunnel**      | cloudflared                    | Public ingress without exposing home WAN |
| **DNS**         | external-dns                   | Record sync                              |
| **TLS**         | cert-manager                   | Certificate lifecycle                    |
| **GPU**         | AMD R9700 + NVIDIA RTX 2070 (full passthrough) | LLM inference on control-1 (R9700), time-sliced media/inference (2070) |
| **Storage**     | Rook-Ceph, OpenEBS Hostpath    | Tiered by durability requirement         |
| **Databases**   | CloudNative-PG, Dragonfly      | Postgres clusters, in-memory store       |
| **Secrets**     | SOPS + age                     | Encrypted manifests, zero plain-text     |
| **Backups**     | kopiur (Kopia-native)          | Per-app PV snapshots + restores          |
| **Observability** | VictoriaMetrics (vmagent scrapes), Grafana, Gatus | Metrics, dashboards, uptime |

---

## 🖥️ Hardware

| Role      | Host        | CPU                     | RAM          | GPU                                  | Network              | Storage                                        |
|-----------|-------------|-------------------------|--------------|--------------------------------------|----------------------|------------------------------------------------|
| control-1 | TrueNAS VM  | Ryzen 5800X → 6 cores   | 64 GB (of 128) | AMD Radeon AI PRO R9700 + NVIDIA RTX 2070 — full passthrough | 10G NIC (running 2.5 Gbps) | Samsung PM983 1.92 TB NVMe (boot 500 GB · Ceph 800 GB) |
| control-2 | Chuwi UBox  | Ryzen 6600H (6 cores)   | 32 GB DDR5   | Radeon 660M (APU)                    | 2× 2.5G (1 used)     | Boot Micron 7450 Pro 480 GB · Ceph Samsung 980 Pro 1 TB |
| control-3 | Chuwi UBox  | Ryzen 6600H (6 cores)   | 32 GB DDR5   | Radeon 660M (APU)                    | 2× 2.5G (1 used)     | Boot Micron 7450 Pro 480 GB · Ceph Micron 7450 Pro 960 GB |

All nodes are control-plane *and* worker nodes; the R9700 on control-1 is the dedicated inference GPU and the RTX 2070 is shared by time-slicing.
Drive details, PLP and write-cache policy: [docs/drives.md](docs/drives.md).

---

## 📦 What's running

<details>
<summary>🤖 <b>AI & Agents</b> — local agent fleet + inference (namespace <code>ai/</code>)</summary>

| App          | Purpose                                                    |
|--------------|------------------------------------------------------------|
| **Hermes**   | Autonomous agentic harness                                 |
| **OpenCode** | CLI coding agent for repo work                             |
| **ToolHive** | Unified MCP server gateway                                 |
| **agentgateway** | LLM gateway: keys, routing, fallback, Headroom compression |
| **Headroom** | Prompt compression for chat requests via agentgateway      |
| **OmniRoute**| LLM routing                                                |
| **LLMKube**  | K8s-native LLM model management (radiance/llama.cpp)       |
| **Memini**   | Long-term memory for agents                                |
| **Paseo**    | Web UI to run and manage coding agents                     |
| **PasteGuard** | Masks secrets in requests to free cloud models           |
| **8-ball**   | Decisions with Decider Flash v1.3 and qwen-4 escalation    |

Tuning constraints and benchmark history for the inference stack live in
[`docs/llm-hosting/`](docs/llm-hosting/).

</details>

<details>
<summary>🎬 <b>Media</b> — *arr stack, Jellyfin, theming & library tooling (namespace <code>media/</code>)</summary>

Radarr · Sonarr · Prowlarr · qBittorrent · Seerr · Jellyfin ·
Wizarr · Bazarr · Recyclarr · Cleanrr · Unpackerr ·
FlareSolverr · BRRPolice · FileFlows · Qui · Bitmagnet · Maintainerr · Miru

</details>

<details>
<summary>🏠 <b>Personal & utilities</b> (namespace <code>default/</code>)</summary>

Nextcloud · Homepage (overview) · Karakeep · Change Detection · SearXNG ·
Ghostfolio · IT-Tools · PicoShare · DumbAssets · Forgejo · Mealie · Wakapi ·
Continuwuity · Sable · rsume · finance-os · family-blog · Orbit

</details>

<details>
<summary>🎮 <b>Games</b> (namespace <code>games/</code>)</summary>

Satisfactory

</details>

<details>
<summary>🖨️ <b>Maker</b> (namespace <code>maker/</code>)</summary>

Obico · Spoolman · Mesh Organiser

</details>

<details>
<summary>🌐 <b>Network & edge</b> (namespace <code>network/</code>)</summary>

Cloudflared (tunnel) · Envoy Gateway (L7) · k8s-gateway (internal DNS) · external-dns ·
External-Service · SMTP-Relay · Cloudflare-DDNS

</details>

<details>
<summary>🔭 <b>Observability & autoscaling</b> (namespace <code>observability/</code>)</summary>

Prometheus Operator CRDs · Grafana · Gatus (uptime) · Siren ·
VictoriaMetrics · VictoriaLogs · KEDA (event-driven scaling) ·
kube-state-metrics · Kromgo (cluster stats badges) ·
Kepler (power metrics) · talos-log-relay (Talos logs to VictoriaLogs) ·
custom exporters

</details>

<details>
<summary>🗄️ <b>Databases</b> (namespace <code>database/</code>)</summary>

CloudNative-PG (Postgres clusters with WAL archiving) · Klio (Postgres backup operator and server) · Dragonfly (Redis-compatible)

</details>

<details>
<summary>🛡️ <b>Security</b> (namespace <code>security/</code>)</summary>

CrowdSec (fail2ban-style intrusion detection) · KGuardian (eBPF network &
security monitoring) · Pocket ID (passkey single sign-on) · Trivy-Operator
(image & CVE scanning)

</details>

<details>
<summary>⛓️ <b>System & platform</b> (namespaces <code>kube-system/</code>, <code>flux-system/</code>, …)</summary>

Cilium · CoreDNS · Spegel (local path) · descheduler · etcd-defrag ·
metrics-server · reloader · snapshot-controller · node-problem-detector ·
generic-device-plugin · AMD and NVIDIA GPU undervolt · actions-runner-controller (self-hosted
GitHub runners) · Flux · Konflate · Rook-Ceph · OpenEBS · cert-manager ·
kopiur (backup machinery) · Kopia (backup browser) · system-upgrade (Talos upgrades) ·
renovate-operator · NVIDIA GPU Operator · TrueNAS CSI ·
Kritika (namespace kritika/) · Forgejo runner (namespace forgejo-runner/) ·
Monero node + P2Pool, solar-gated Pearl miner (namespace web3/)

</details>

---

## 🧠 AI stack

Local-first: agents run *on* the cluster and reach it *through* a gated MCP
gateway — no cloud LLM in the loop by default.

```mermaid
flowchart TB
    subgraph Surfaces[Agent surfaces]
        H[Hermes]
        OC[OpenCode]
    end

    subgraph Gateway[MCP gateway]
        TH[ToolHive]
    end

    subgraph Backends[Backends]
        HA[Home Assistant]
        GH[GitHub]
        MG[Memory graph]
        K8S[Cluster ops]
    end

    subgraph Inference[Inference — R9700 on control-1]
        LLM[radiance via LLMKube]
    end

    H --> TH
    OC --> TH
    TH --> HA
    TH --> GH
    TH --> MG
    TH --> K8S
    H -->|routing| LLM
```

- **Inference** runs on the R9700 passthrough; model staging, tuning
  constraints, and benchmark history: [`docs/llm-hosting/`](docs/llm-hosting/).
- **ToolHive** is the single MCP surface for all agents; one gateway instead of per-app MCP sprawl.
- **Memini** gives agents long-term memory that persists across sessions and clients.

---

## 🛡️ Operational pillars

### 🌪️ Strict GitOps

Every change reaches the cluster through Git. Flux suspends are a deliberate
manual signal — a paused Kustomization is not "broken", it's an in-flight
maintenance pause, and it is not reverted on sight.

### 🤖 Agent-readable conventions

Operational knowledge lives where agents load it: [AGENTS.md](AGENTS.md)
(three-tier safety model: always / ask-first / never),
[.agents/learned-preferences.md](.agents/learned-preferences.md) and
[.agents/learned-workspace.md](.agents/learned-workspace.md) (maintained by
continual learning), and
[.agents/skills/](.agents/skills) — one `SKILL.md` per workflow.

### 💾 Backups — per-app, Kopia-native

kopiur declares a `SnapshotPolicy` + `SnapshotSchedule`
per app; restores are passive (`dataSourceRef`-triggered) and documented in
[docs/kopiur-restore.md](docs/kopiur-restore.md).

### 🔭 Observability

vmagent scrapes the fleet; Grafana dashboards, Gatus uptime,
VictoriaMetrics/Logs for long retention, KEDA for scale-to-zero workloads, and
Kromgo feeds the live badges at the top of this file.

### 🛟 CI

GitHub Actions workflows live in [`.github/workflows/`](.github/workflows/).

---

## 📚 Documentation

| Doc                       | What it's for                              |
|---------------------------|--------------------------------------------|
| [Useful commands](docs/useful_commands.md) | flux / just / talos reference + app runbooks |
| [LLM hosting](docs/llm-hosting/) | radiance and qwen-4 records, vLLM-era tuning constraints + benchmark history |
| [NVIDIA RTX 2070](docs/nvidia-gpu-control-1.md) | control-1 setup, change checks and GPU workloads |
| [Storage benchmarks](docs/storage_benchmarks.md) | measured storage-class performance |
| [Kopiur restore](docs/kopiur-restore.md) | backup/restore procedure |
| [Database](docs/database/) | database operations |
| [XMRig solar mining](docs/xmrig-solar-mining.md) | solar-powered mining setup |

Repo layout: `kubernetes/` (manifests) · `talos/` (machine configuration) ·
`docs/` (runbooks) · `.agents/` (task-specific guidance) ·
[`.justfile`](.justfile) + [`.mise.toml`](.mise.toml) (tooling).

---

## 🙏 Acknowledgements

Based on the excellent [cluster-template](https://github.com/onedr0p/cluster-template)
by [@onedr0p](https://github.com/onedr0p) — thank you and the community for
the foundation this cluster was built on.

<div align="center">

<sub>Continuously reconciling since <b>April 2021</b>.</sub>

</div>
