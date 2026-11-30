# Week 6 query evidence

## Staff dashboard join

This checkpoint covers FR-04 and Part 2 of issue #6, tracked by sub-issue #9.

Mito keeps the customer's nickname on the ticket. The queue query joins its PC type and optionally assigned station. The LEFT JOIN retains waiting and held tickets whose station is still NULL.

```sql
SELECT t.id, t.nickname, t.service_id, s.name AS service,
       t.status, t.created_at, t.held_until, p.id AS station_id
FROM tickets t
JOIN services s ON s.id = t.service_id
LEFT JOIN stations p ON p.id = t.station_id
WHERE t.status IN ('waiting', 'called', 'on-hold')
  AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
ORDER BY t.created_at, t.id
```

The service filter is a bound parameter. Creation time and ID give a stable arrival order, including tickets created at the same time.

### SELECT counts

Measured using SQLAlchemy's `before_cursor_execute` event around a complete Flask test-client request to `/staff` on PostgreSQL. Each request started with a fresh session. Fixtures had equal creation timestamps, two PC types, one held ticket, one called ticket assigned to a PC, and the remaining tickets waiting.

| Active tickets | Filter | Before SELECTs | After SELECTs | Queue SELECTs after | Returned rows |
| --- | --- | --- | --- | --- | --- |
| 4 | All PC types | 7 | 7 | 1 | 4 |
| 4 | First PC type | 8 | 8 | 1 | 2 |
| 30 | All PC types | 7 | 7 | 1 | 30 |
| 30 | First PC type | 8 | 8 | 1 | 15 |

The original Mito dashboard already loaded all PC types before rendering its template. SQLAlchemy reused those objects for the ticket-to-service relationships, so the measured baseline query count stayed constant as the queue grew. The new query explicitly returns the nickname, PC type name and assigned station in one queue SELECT.

The other six SELECTs are the two expiration checks, PC-type choices, station inventory, latest station update, and per-type availability. A nonzero filter adds one PC-type existence check.

### Row check

For every request, the returned queue IDs were compared with a separate query selecting active tickets in `created_at, id` order. All rows and counts matched. The first-type filter returned 2 of 4 and 15 of 30 tickets. Unknown PC type `999999` and filter `0` returned the complete queue, matching the existing dashboard behavior. Unassigned waiting and held tickets remained visible, and assigned called tickets retained their PC ID.

All requests returned HTTP 200, including both desktop-table and mobile-card template rendering and the call-next panel. Fixtures and request changes ran inside an outer PostgreSQL transaction that was rolled back after the checks.
