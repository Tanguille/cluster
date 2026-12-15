# Pocket ID

Pocket ID (`security/pocket-id`, public at `pocket-id.${SECRET_DOMAIN}`, `/api/admin` LAN only) is the login for every app with a browser UI. Put a new app on it unless it falls under an exception below. Users and the `admins` group live in the Pocket ID admin UI; every client admits only `admins`.

## Which way

1. **Native OIDC** when the app supports it and keeps a local login: a `PocketIDOIDCClient` in `kubernetes/apps/<ns>/<app>/oidc/` with its own `<app>-oidc` Flux Kustomization (`dependsOn` pocket-id, never in the app's own Kustomization). Rename the Secret keys to the app's variables with `spec.secret.keys` and load it with `envFrom`. Merge the client first and the app config after, so no pod waits on a missing Secret. Examples: `default/mealie`, `default/orbit`, `security/crowdsec`.
2. **Gateway login** for anything else: add an entry to `kubernetes/apps/security/pocket-id/gateway-oidc/resourceset.yaml` (`name` = the HTTPRoute, `namespace`, `host`). Envoy then redirects every request without a session to Pocket ID. To gate one rule only, name the route's rules and set `section` (see `omniroute`).
3. **Leave it alone** when something other than a browser calls the hostname: a pod, a mobile or desktop app, a CLI, a device, a webhook. Check 7 days of envoy access logs for the host first. Also left alone: public sites, Vaultwarden (recovery), and devices on their own LAN address.

A gated app's Homepage widget must use the in-cluster Service URL; add a NetworkPolicy peer for Homepage when the app only admits envoy.

## Runbooks

Nextcloud and Forgejo keep the provider in their database: see [useful commands](useful_commands.md).
