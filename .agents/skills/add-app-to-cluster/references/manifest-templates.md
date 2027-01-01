# Add-app manifest templates

Adapt paths, namespaces, images, and ports to the target application.

## ks.yaml

```yaml
---
# yaml-language-server: $schema=https://k8s-schemas.home-operations.com/kustomize.toolkit.fluxcd.io/kustomization_v1.json
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: &app <app-name>
  namespace: <namespace>
spec:
  interval: 30m
  path: ./kubernetes/apps/<namespace>/<app-name>/app
  prune: true
  # sourceRef comes from the cluster-apps defaults patch (kubernetes/flux/cluster/ks.yaml: kind and
  # namespace) and kubernetes/components/common (name: the namespace's ExternalArtifact; it also sets
  # targetNamespace), which overwrite any value set here; the patch does the same to a plain GrafanaDashboard's instanceSelector
  # and allowCrossNamespaceImport. Without sourceRef this file fails its $schema; that is expected.
  # dependsOn:
  #   - name: <other-app>
  # stateful apps: uncomment for kopiur-backed persistence — full var list in
  # .agents/skills/backup-restore/references/restore-pvc.md#enable-backups-for-an-app
  # components:
  #   - ../../../../components/kopiur
  # postBuild:
  #   substitute:
  #     APP: *app
  #     PVC_CAPACITY: <size>
```

## app/kustomization.yaml

```yaml
---
# yaml-language-server: $schema=https://json.schemastore.org/kustomization
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - helmrelease.yaml
```

## app/helmrelease.yaml (dedicated OCI chart)

```yaml
---
# yaml-language-server: $schema=https://k8s-schemas.home-operations.com/helm.toolkit.fluxcd.io/helmrelease_v2.json
apiVersion: helm.toolkit.fluxcd.io/v2
kind: HelmRelease
metadata:
  name: <app-name>
spec:
  interval: 1h
  chart:
    kind: OCIRepository
    spec:
      ref:
        tag: <chart-version>
      url: oci://<registry>/<owner>/<chart>
  values: {}
```

## app/helmrelease.yaml (app-template)

```yaml
---
# yaml-language-server: $schema=https://raw.githubusercontent.com/bjw-s-labs/helm-charts/main/charts/other/app-template/schemas/helmrelease-helm-v2.schema.json
apiVersion: helm.toolkit.fluxcd.io/v2
kind: HelmRelease
metadata:
  name: &app <app-name>
spec:
  interval: 30m
  chartRef:
    kind: OCIRepository
    name: app-template

  values:
    controllers:
      <app-name>:
        strategy: RollingUpdate  # drop for RWO ceph-block: Recreate is the chart default

        annotations:
          reloader.stakater.com/auto: "true"

        containers:
          app:
            image:
              repository: <image-repo>
              tag: <tag>  # plain upstream tag; Renovate pins the digest
            resources:
              requests:
                cpu: 5m
                memory: 16Mi
              limits:
                cpu: 500m
                memory: 512Mi
            securityContext:
              allowPrivilegeEscalation: false
              readOnlyRootFilesystem: true
              capabilities: { drop: ["ALL"] }

    defaultPodOptions:
      securityContext:
        # match the image's expected uid (568 = home-operations convention)
        runAsNonRoot: true
        runAsUser: 568
        runAsGroup: 568
        # fsGroup: 568  # with a PVC only, like config below
        # fsGroupChangePolicy: OnRootMismatch
        seccompProfile: { type: RuntimeDefault }

    service:
      app:
        ports:
          http:
            port: <port>

    route:
      app:
        hostnames:
          - "{{ .Release.Name }}.${SECRET_DOMAIN}"
        parentRefs:
          - name: envoy-internal
            namespace: network

    persistence:
      # config:
      #   existingClaim: *app  # pairs with the kopiur component in ks.yaml
      tmp:
        type: emptyDir  # readOnlyRootFilesystem crashes many apps without a writable /tmp
```

## Optional: sops secret

Create `app/secret.sops.yaml` (Secret named `<app-name>-secret`), encrypt with sops, then wire it.
This is the app's **only** sops file: a second Secret (an API key for a gateway, a token for a
sidecar) becomes a second document in the same file, separated by `---` and with its own `sops:`
stanza — never a second `*.sops.yaml` beside it.

```yaml
# app/kustomization.yaml
resources:
  - helmrelease.yaml
  - secret.sops.yaml
```

```yaml
# helmrelease.yaml, under containers.app
            envFrom:
              - secretRef:
                  name: <app-name>-secret
```

## Optional: configMapGenerator (config files)

```yaml
# app/kustomization.yaml
configMapGenerator:
  - name: <app-name>-configmap
    files:
      - config/<file>.yaml
    options:
      annotations:
        # only when the config contains literal ${VAR} — Flux postBuild substitutes it away otherwise
        kustomize.toolkit.fluxcd.io/substitute: disabled
generatorOptions:
  disableNameSuffixHash: true
```

## Namespace kustomization entry

```yaml
resources:
  - ./<app-name>/ks.yaml
```
