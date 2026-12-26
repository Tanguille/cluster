# `pg_stat_statements`

## Overhead of `pg_stat_statements`

It is **not free**, but for typical clusters it is **small** compared to query execution:

- **CPU:** A little work on each statement to normalize text and hash into the shared hash table.
- **Memory:** Bounded by **`pg_stat_statements.max`** (each entry holds a normalized query text and counters). If you are memory-constrained, lower `max` before disabling the extension.
- **`track`:** **`top`** (the Postgres default) records only **top-level** statements; **`all`** also counts nested statements (e.g. inside functions) and costs more. Postgres docs recommend **`top`** for many production workloads.
- **`track_utility`:** **off** in `cluster.yaml`, because `ALTER ROLE ... PASSWORD` and other utility statements are stored with their literals, readable to every `pg_monitor` role. Turning it off keeps the entries already recorded; clear those as superuser on each instance: `SELECT pg_stat_statements_reset(userid, dbid, queryid) FROM pg_stat_statements WHERE query ~* 'password';`

If you need **zero** statement tracking, remove every `pg_stat_statements.*` parameter: CNPG then drops the library and the extension, and top-query tooling goes with them.

## `pg_stat_statements` (top queries for tuning)

Because `cluster.yaml` sets `pg_stat_statements.max`, CNPG adds `pg_stat_statements` to `shared_preload_libraries` and creates the extension in every database with `datallowconn`.

## Rollout

Changing **`shared_preload_libraries`** requires a **rolling restart** of Postgres pods; schedule a short maintenance window if needed. Apply **only** this config change in one commit if you also change extension images—see [CloudNative-PG](https://cloudnative-pg.io/documentation/) guidance on avoiding simultaneous risky changes.
