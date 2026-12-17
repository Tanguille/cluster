-- App owners can create functions in public; without this the job would run their look-alikes as maintenance.
set search_path = pg_catalog;

-- Deletes that leave a few rows per page bloat btree indexes: only fully empty pages are reused, whatever autovacuum does.
-- Expected size is rows x (key width + 16 bytes) at 90% fill. Indexes without full column statistics are skipped.
select format('reindex (concurrently, verbose) index %s', i.oid::regclass)
from pg_index x
join pg_class i on i.oid = x.indexrelid
join pg_am m on m.oid = i.relam and m.amname = 'btree'
cross join lateral (
  select sum(avg_width) as width
  from pg_stats
  where tableid = x.indrelid and attnum = any(x.indkey)
  having count(*) = x.indnatts
) k
where i.relnamespace::regnamespace::text !~ '^pg_'
  and x.indisvalid
  and i.reltuples >= 0
  and pg_relation_size(i.oid) > greatest(8 * 1024 * 1024, 3 * i.reltuples * (k.width + 16) / 0.9)
\gexec

-- A failed concurrent build leaves an invalid copy that still takes writes; only the table's owner can drop it.
-- A running build leaves invalid indexes on its table until it ends, so skip tables with one in progress.
do $$
declare bad text := (
  select string_agg(indexrelid::regclass::text, ', ') from pg_index
  where not indisvalid and indrelid not in (select relid from pg_stat_progress_create_index)
);
begin
  if bad is not null then raise exception 'invalid indexes in %: %', current_database(), bad; end if;
end $$;
