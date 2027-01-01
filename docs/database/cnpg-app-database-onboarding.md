# App database onboarding: CNPG `Database` and `DatabaseRole` CRs

Apps in this repo get their PostgreSQL role and database **declaratively from CloudNativePG**, not
from an init-container.

Each onboarded app has:

- a **`DatabaseRole`** CR: the login role, with its password read from a per-app Secret, and
- a **`Database`** CR: the database, its owner, its extensions, and who may connect to it.

Both render from one `inputs` entry in `databases/resourceset.yaml` and live in the `database` namespace.

The app's runtime connection string (`DATABASE_URL` / `POSTGRES_*`) connects through the
relevant pgbouncer pooler.

## Layout

| Path | What |
|------|------|
| `cloudnative-pg/databases/resourceset.yaml` | `ResourceSet` with one `inputs` entry per app; renders its `DatabaseRole` and `Database` (role only with `database: disabled`) |
| `cloudnative-pg/databases/roles/<app>.sops.yaml` | `kubernetes.io/basic-auth` Secret (`<app>-db`) holding the role password |
| `cloudnative-pg/databases/orbit.yaml` | The exception: a database with its own locale |

The Flux Kustomization **`cloudnative-pg-databases`** (`dependsOn: cloudnative-pg-cluster`, `wait: true`)
reconciles all of it. It is separate from `cloudnative-pg-cluster` so a single DB-provisioning failure
can't stall the cluster Kustomization and cascade to every app depending on it.

> **Why not next to each app.** CNPG resolves the Cluster and the password Secret in the CR's own
> namespace, so all of it must live in `database`. Revisit if
> [cloudnative-pg#6043](https://github.com/cloudnative-pg/cloudnative-pg/issues/6043) lands.

New apps depend on `cloudnative-pg-databases`, which creates their role and database.

## Adoption vs. creation

These resources were introduced to **adopt** databases/roles that already existed (created by the
old init-container). One setting makes adoption safe, and it is set **even though it equals the CRD
default**, as the load-bearing data-safety signal:

- **`Database.spec.databaseReclaimPolicy: retain`** — if the CR is deleted or pruned, CNPG must
  **not** drop the underlying database.

CNPG **enforces** the role password, so the Secret must hold the app's existing runtime credential or the
app is locked out. Never regenerate it, and leave `password.mode: generate` off: nothing syncs a new
password into the app's own Secret.

> **Role attributes are fully declarative.** CNPG reconciles every *unspecified* role attribute to
> its default (no `login`/`createdb`/`createrole`/`superuser`/`replication`/`bypassrls`). So
> `login: true` alone is faithful for a plain app role — but any non-default attribute on the live
> role must be declared or it is reset. CNPG applies a `DatabaseRole` when its spec or Secret changes and
> does not revert a manual `ALTER ROLE` in between.

## Onboarding a new app: three touch points

1. Add `cloudnative-pg/databases/roles/<app>.sops.yaml`: a `kubernetes.io/basic-auth` Secret named
   `<app>-db` with `username`/`password` (the app's existing DB credentials), and label
   `cnpg.io/reload: "true"`. SOPS-encrypt it.
2. Reference it in `cloudnative-pg/databases/kustomization.yaml` (`- roles/<app>.sops.yaml`).
3. Add an `inputs` entry in `cloudnative-pg/databases/resourceset.yaml`: `name` is the database and the Secret
   prefix, and the role with `-` replaced by `_` (`paperless-ngx` logs in as `paperless_ngx`). Add `extensions:`
   if the DB uses any, `connect:` for any other role that must reach it, `inRoles:` for role memberships. Any
   other role attribute needs a new field in the template first.

### Gotchas

- **Who may connect.** Only the owner, the roles in `connect:`, the metrics exporter and the nightly
  reindex job can; `PUBLIC` is revoked. Another role gets `permission denied for database` until it is listed.
  The job's `maintenance` role connects through its membership of `cnpg_metrics_exporter`
  (`databases/reindex/databaserole.yaml`), so it needs no `connect:` entry.
- **Owner ALTER.** If the live database is owned by `postgres` rather than the app role, the
  `Database` CR's `owner:` triggers a one-time, idempotent `ALTER DATABASE … OWNER TO <role>` on
  first reconcile, then converges. `owner:` is required and stays as declarative state — there is
  nothing to remove afterward. After first apply, confirm convergence:

  ```sh
  db=memini
  primary=$(kubectl -n database get cluster postgres16 -o jsonpath='{.status.currentPrimary}')
  kubectl -n database exec "$primary" -c postgres -- psql -U postgres -tAc \
    "SELECT datname, pg_catalog.pg_get_userbyid(datdba) FROM pg_database WHERE datname = '$db';"
  ```

- **Extensions.** Declare them in the input's `extensions:` list. PostgreSQL, pgvector and VectorChord images
  come from the signed Home Operations catalog pinned in `cloudnative-pg/app/catalog.yaml`. Review the
  PostgreSQL and extension images together when updating the digest, since a catalog change can roll the
  cluster. The `pgvector pin matches image` CI job checks the `vector` pin against the catalog image, and
  `ExtensionVersionDrift` fires if a database lags its image. A wrong pin can block dependent Kustomizations.
- **Startup options and poolers.** PgBouncer drops the startup `options` parameter, so settings an app
  sends that way never arrive. Set them on the role instead (`ALTER ROLE <app> SET ...`), applied once as
  superuser on the primary and lost if the role is recreated.

## Validation before applying

1. Render the ResourceSet and dry-run it against the live CNPG admission webhook:
   `flate build ks cloudnative-pg-databases -n database | kubectl apply --server-side --force-conflicts --dry-run=server -f -`.
2. `kustomize build` the touched app dir.
3. Confirm every edited `*.sops.yaml` is re-encrypted (`ENC[…]`, no plaintext) before committing.
