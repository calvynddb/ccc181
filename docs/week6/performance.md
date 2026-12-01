# Waiting-queue index performance

Part 6 of [issue #6](https://github.com/calvynddb/ccc181/issues/6), tracked in [#13](https://github.com/calvynddb/ccc181/issues/13), measures the ordered queue used by FR-02 and FR-04. Measurements were taken on December 1, 2026 with PostgreSQL 17 in the local Docker database server.

## Dataset and method

The benchmark used a separate temporary database named `mito_week6_index_aaf2cb2b4e7a`. It was built through the Week 4 migrations and Mito's seed command. The seed created Standard PCs with ID 1, VIP PCs with ID 2, and twelve stations. A synthetic dataset added 200,000 tickets for fifty repeating customer nicknames across a ninety-day horizon. It contained 20,000 waiting, 140,000 served, 20,000 no-show and 20,000 left tickets. Each PC type had 10,000 waiting tickets. Served tickets had a matching station and call time, no-shows had a call time, and departures had a departure time so the fixture satisfied Mito's constraints.

The following insert generated the fixture after seeding the empty benchmark database.

```sql
INSERT INTO tickets
    (nickname, service_id, status, created_at, station_id, called_at, left_at)
SELECT 'Test ' || (1 + n % 50),
       CASE WHEN (n / 10) % 2 = 0 THEN 1 ELSE 2 END,
       CASE WHEN n % 10 = 0 THEN 'waiting'
            WHEN n % 10 <= 7 THEN 'served'
            WHEN n % 10 = 8 THEN 'no-show' ELSE 'left' END,
       now() - interval '90 days' + n * interval '38 seconds',
       CASE WHEN n % 10 BETWEEN 1 AND 7
            THEN CASE WHEN (n / 10) % 2 = 0 THEN 'PC-01' ELSE 'PC-09' END END,
       CASE WHEN n % 10 BETWEEN 1 AND 8
            THEN now() - interval '90 days' + n * interval '38 seconds'
                 + interval '5 minutes' END,
       CASE WHEN n % 10 = 9
            THEN now() - interval '90 days' + n * interval '38 seconds'
                 + interval '10 minutes' END
FROM generate_series(1, 200000) AS n;
```

`VACUUM ANALYZE tickets` ran before both measurements to refresh planner statistics and the visibility map. Both plans came from this exact query on the same rows. No planner settings were forced. Selecting IDs measures the ordered waiting-line lookup, which is also the inner ordering needed by position and call-next queries.

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

## Before

The database was at migration `f837738006a7`. Its ticket primary key was the only ticket index.

```text
Sort  (cost=5851.31..5876.13 rows=9931 width=12) (actual time=21.960..22.592 rows=10000 loops=1)
  Sort Key: created_at, id
  Sort Method: quicksort  Memory: 697kB
  ->  Seq Scan on tickets  (cost=0.00..5192.00 rows=9931 width=12) (actual time=0.010..20.047 rows=10000 loops=1)
        Filter: ((service_id = 2) AND ((status)::text = 'waiting'::text))
        Rows Removed by Filter: 190000
Planning Time: 0.325 ms
Execution Time: 23.295 ms
```

## Migration

The indexes are declared in `models.py` and were generated with Flask-Migrate, reviewed, then applied through [migration 4ac838817609](../../migrations/versions/4ac838817609_add_ticket_indexes.py).

| Index | Columns and predicate | Purpose |
| --- | --- | --- |
| `ix_tickets_service_id` | `service_id` | Look up all tickets referencing a PC type, including historical tickets during foreign-key checks. |
| `ix_tickets_waiting` | `(service_id, created_at, id) WHERE status = 'waiting'` | Select one type's waiting line in arrival order. `id` makes equal timestamps deterministic and covers the measured ID lookup. |
| `ix_tickets_created_at` | `created_at` | Support timestamp-range ticket reads. The current daily report groups Manila dates across all rows, so that report can still choose a sequential scan. |

Mito stores nicknames directly on tickets. The PC-type foreign key supplies the full-table join index in this schema. The partial queue index contains waiting rows only. All three indexes add storage and write maintenance work.

## After

The same database was upgraded to `4ac838817609`.

```text
Index Only Scan using ix_tickets_waiting on tickets  (cost=0.29..377.40 rows=9892 width=12) (actual time=0.027..1.499 rows=10000 loops=1)
  Index Cond: (service_id = 2)
  Heap Fetches: 0
Planning Time: 0.130 ms
Execution Time: 2.046 ms
```

The scan and sort took 23.295 ms before the migration. The index-only scan took 2.046 ms afterward, about 11.4 times faster in this run, and supplied arrival order directly. Its zero heap fetches reflect the selected columns and refreshed visibility map. A query selecting full ticket rows can fetch heap pages, and timings vary with the data, cache and workload.

## Correctness and rebuild checks

The ordered list of 10,000 matching ticket IDs was identical before and after the migration. Flask-Migrate's schema check reported `No new upgrade operations detected.` after upgrading.

The temporary database was then downgraded to `base`, upgraded through every migration, and seeded again. The rebuilt database contained two PC types, twelve stations and zero tickets, and a second schema check reported no pending changes. This verifies that both index creation and removal work through migration history. The temporary benchmark database was removed after these checks.
