# Pocket ID

Pocket ID (`security/pocket-id`, public at `pocket-id.${SECRET_DOMAIN}`, `/api/admin` LAN only) is the login for every app with a browser UI. Put a new app on it unless it falls under an exception below. Users and the `admins` and `family` groups live in the Pocket ID admin UI; every client admits `admins`, and some also `family`. Set a client's groups in git (`kubernetes/apps/security/pocket-id/gateway-oidc/`): the operator reverts groups changed in the UI.

## Storage

The replicas share the `pocket-id` database on `postgres16`, uploads included. The SQLite volume and its backup schedule are gone (2026-12-20); the kopiur snapshots of it stay in the `kopia-s3` repository as discovered snapshots.

Moving data from SQLite needs the database provisioned but the replicas not yet switched to it, because Pocket ID started on an empty database is a fresh install. Run `pocket-id export` on the old instance, then `pocket-id import` with the same `ENCRYPTION_KEY`, the new `DB_CONNECTION_STRING`, `HA_ENABLED=true` and `FILE_BACKEND=database`. The old instance keeps serving, so anything written to it after the export is lost: add no passkeys and edit no users or clients from the export until the replicas are up.

To roll back, restore the newest `pocket-id` snapshot from `kopia-s3` into a new `pocket-id` PVC (`kubectl kopiur` in `kopiur-system`), then revert the commit that switched to Postgres. Changes made since the switch are lost.

## Which way

1. **Native OIDC** when the app supports it and non-browser clients also call the host or several users need their own accounts: a `PocketIDOIDCClient` with the app's namespace in `kubernetes/apps/security/pocket-id/gateway-oidc/resourceset-native.yaml`. Rename the Secret keys to the app's variables with `spec.secret.keys` and load it with `envFrom`. Merge the client first and the app config after, so no pod waits on a missing Secret; the app's Kustomization never `dependsOn` gateway-oidc. Examples: `mealie`, `orbit`. Nextcloud and Forgejo keep the provider in their database: see [useful commands](useful_commands.md).
2. **Gateway login** for any other browser UI: add the route under its namespace in `kubernetes/apps/security/pocket-id/gateway-oidc/resourceset-gateway.yaml` (fields are described at its top). Envoy then redirects every request without a session to Pocket ID.
3. **Leave it alone** when something other than a browser calls the hostname and the app has no native OIDC: a pod, a mobile or desktop app, a CLI, a device, a webhook. Check 7 days of envoy access logs for the host first. Also left alone: public sites, Vaultwarden (recovery), and devices on their own LAN address.

One login per host: an app behind the gateway login has its own login switched off (`none`, `External` or anonymous), so every pod its NetworkPolicies admit gets in without a login (any pod in the cluster when it has none), and it never also gets native OIDC. Repair-critical UIs (Rook) and apps whose own login guards secrets from in-cluster pods (omniroute, unpackerr) keep theirs.

The LAN is trusted: Grafana (anonymous viewer) has no login, so any LAN device can read metrics and cluster logs through it. The `mcp` host is the exception, because its tools can change things: clients send `Authorization: Bearer <key>`, the `clients` value in the `mcp-unified-api-key` Secret in `kubernetes/apps/ai/toolhive/app/secret.sops.yaml`.

A gated app's Homepage widget must use the in-cluster Service URL; add a NetworkPolicy peer for Homepage when the app only admits envoy.
