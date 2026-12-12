# Kubernetes Guidance

- Manage cluster state through Flux manifests in this repository; do not edit live resources directly.
- Match nearby applications and components before introducing a new pattern.
- Validate Kubernetes or mixed changes with `bash .agents/skills/pr-review/scripts/validate-pr.sh` before declaring work complete.
- Read [learned workspace facts](../.agents/learned-workspace.md) only when its trigger keywords match the task.
- Use `${SECRET_DOMAIN}` for URLs; never hardcode domains.
- Use YAML anchors only within one `---` document; Kustomize does not resolve anchors across documents.
- Store secrets with SOPS; never commit plaintext secrets or `age.key`.
- Child `ks.yaml` files set only `sourceRef.name: <namespace>-<app>`, the ExternalArtifact `kubernetes/flux/cluster/artifactgenerator.yaml` publishes for their app directory; flux-system children stay on the GitRepository. Plain GrafanaDashboards omit `instanceSelector`/`allowCrossNamespaceImport`. The cluster-apps defaults patch (`kubernetes/flux/cluster/ks.yaml`) injects the rest, so those files fail their `$schema` standalone by design.
- An app Kustomization's `lastAppliedRevision` is `latest@sha256:...`; compare Git SHAs with `lastAppliedOriginRevision`.
- Use lowercase-dash Kubernetes names. Applications live under `kubernetes/apps/<namespace>/<app>/`; follow peer layouts and include `ks.yaml`. `<namespace>-<app>` must be unique: one bad name stops the ArtifactGenerator and freezes every app. App files reference only their own directory and `kubernetes/components/`, the only other content of the artifact.
- Set `wait: true` on any Kustomization another one lists in `dependsOn`; without it the edge is satisfied once manifests are applied, before the HelmRelease or CRDs are Ready. A target with curated `healthChecks` keeps those instead: `wait: true` makes Flux ignore `healthChecks`.
- Across apps, `dependsOn` waits for Ready, not for the same commit: ship a CRD bump or a new database in an earlier PR than its consumer.
- Check new or changed selectors and label references (NetworkPolicy peers, affinity, ServiceMonitor ports, alert annotations) against the labels and ports the target actually has, rendered or live.
- Ask before applying or reconciling live resources or decrypting or editing SOPS secrets.
