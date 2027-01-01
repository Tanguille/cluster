# Kubernetes Guidance

- Manage cluster state through Flux manifests in this repository; do not edit live resources directly.
- Match nearby applications and components before introducing a new pattern.
- Validate Kubernetes or mixed changes with `bash .agents/skills/pr-review/scripts/validate-pr.sh` before declaring work complete.
- Read [learned workspace facts](../.agents/learned-workspace.md) only when its trigger keywords match the task.
- Use `${SECRET_DOMAIN}` for URLs; never hardcode domains.
- Use YAML anchors only within one `---` document; Kustomize does not resolve anchors across documents.
- Store secrets with SOPS; never commit plaintext secrets or `age.key`. Each app's `app/` directory holds exactly one `secret.sops.yaml` (multi-document allowed); sub-component directories outside `app/` are separate units.
- Child `ks.yaml` files omit `targetNamespace`: `kubernetes/components/common` sets it to the directory's namespace and overwrites any other value, so an object for another namespace belongs in that namespace's directory.
- Child `ks.yaml` files omit `sourceRef`, and plain GrafanaDashboards omit `instanceSelector`/`allowCrossNamespaceImport`: the cluster-apps defaults patch (`kubernetes/flux/cluster/ks.yaml`) injects them, and `kubernetes/components/common` names each namespace's ExternalArtifact as the source (flux-system stays on the GitRepository), so those files fail their `$schema` standalone by design.
- An app Kustomization's `lastAppliedRevision` is `latest@sha256:...`; compare Git SHAs with `lastAppliedOriginRevision`.
- Use lowercase-dash Kubernetes names. Applications live under `kubernetes/apps/<namespace>/<app>/`; follow peer layouts and include `ks.yaml`. Each namespace directory is one ExternalArtifact: app files reference only their namespace directory and `kubernetes/components/`.
- Set `wait: true` on any Kustomization another one lists in `dependsOn`; without it the edge is satisfied once manifests are applied, before the HelmRelease or CRDs are Ready. A target with curated `healthChecks` keeps those instead: `wait: true` makes Flux ignore `healthChecks`.
- Across apps, `dependsOn` waits for Ready, not for the same commit: ship a CRD bump or a new database in an earlier PR than its consumer.
- Network policies (NetworkPolicy, CiliumNetworkPolicy, CiliumClusterwideNetworkPolicy) live in one file per directory named `networkpolicy.yaml`, with documents split by `---`. Add a new policy to that file rather than creating another, such as `proxy-isolation.yaml` or `ciliumnetworkpolicy.yaml`.
- Check new or changed selectors and label references (NetworkPolicy peers, affinity, ServiceMonitor ports, alert annotations) against the labels and ports the target actually has, rendered or live.
- Ask before applying or reconciling live resources or decrypting or editing SOPS secrets.
