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
| `cloudnative-pg/databases/resourceset.yaml` | `ResourceSet` with one `inputs` entry per app; renders its `DatabaseRole` and `Database` |
| `cloudnative-pg/databases/roles/<app>.sops.yaml` | `kubernetes.io/basic-auth` Secret (`<app>-db`) holding the role password |
| `cloudnative-pg/databases/orbit.yaml` | The exception: a database with its own locale. Role-only inputs set `database: disabled` |

The Flux Kustomization **`cloudnative-pg-databases`** (`dependsOn: cloudnative-pg-cluster`, `wait: true`)
reconciles all of it. It is separate from `cloudnative-pg-cluster` so a single DB-provisioning failure
can't stall the cluster Kustomization and cascade to every app depending on it.

> **Why these aren't co-located with each app.** `spec.cluster` and
> the role's password Secret are references without a
> namespace field, so CNPG always resolves the Cluster/Secret *in the same namespace as the object
> doing the referencing*. Since `postgres16` lives in `database`, every `Database`, `DatabaseRole` and role
> Secret must too; there is no way to place them in an app's own namespace and have them work.
> This is a known, tracked upstream limitation:
> [cloudnative-pg/cloudnative-pg#6043](https://github.com/cloudnative-pg/cloudnative-pg/issues/6043)
> ("allow cross-namespace Database and Role configuration"). If/when that lands, revisit moving `databases/roles/<app>.sops.yaml` and
> its `databases/resourceset.yaml` entry into each app's own directory — until then, the shared-cluster model here
> requires the centralized layout above.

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
3. Add an `inputs` entry in `cloudnative-pg/databases/resourceset.yaml`: `name` is both the role and the
   database, `extensions:` if the DB uses any, `connect:` for any other role that must reach it.

### Gotchas

- **Who may connect.** Only the owner, the roles in `connect:` and the metrics exporter can; `PUBLIC` is
  revoked. Another role gets `permission denied for database` until it is listed.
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

- **Extensions.** Declare them in the input's `extensions:` list. `vchord` is Renovate-tracked with its extension
  image in `cluster.yaml`. The `vector` pin is manual and must equal the image's bundled `default_version`;
  the `pgvector pin matches image` CI job checks it, and `ExtensionVersionDrift` fires if a database lags the
  image. A wrong pin makes CNPG mark the Database CR not-Ready and blocks every dependent Kustomization.
- **Startup options and poolers.** PgBouncer drops the startup `options` parameter, so settings an app
  sends that way never arrive. Set them on the role instead (`ALTER ROLE <app> SET ...`), applied once as
  superuser on the primary and lost if the role is recreated.

## Validation before applying

1. Render the ResourceSet and dry-run it against the live CNPG admission webhook:
   `flate build ks cloudnative-pg-databases -n database | kubectl apply --server-side --force-conflicts --dry-run=server -f -`.
2. `kustomize build` the touched app dir.
3. Confirm every edited `*.sops.yaml` is re-encrypted (`ENC[…]`, no plaintext) before committing.
4. Confirm the basic-auth password equals the app's existing runtime password.
