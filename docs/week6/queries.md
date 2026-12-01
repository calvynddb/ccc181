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

## Position in each PC-type queue

Part 3, sub-issue #10, covers FR-02 and FR-06. The query ranks every waiting ticket before selecting the requested ticket.

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
           COUNT(*) OVER (PARTITION BY service_id) AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line FROM line WHERE id = :ticket_id
```

PostgreSQL checks used three waiting tickets with identical creation times in one PC type, one in another type, and held and departed tickets. The HTML page and status JSON returned the same position and total. A separate JavaScript check exercised the status refresh callback and its 10-second interval.

| Scenario | Expected | Actual | Match? |
| --- | --- | --- | --- |
| Three tied arrivals | Positions 1, 2, 3, each out of 3, ordered by ID | 1/3, 2/3, 3/3 | Yes |
| Other PC type | 1 of 1 | 1 of 1 | Yes |
| Held, left, served or missing ticket | No position or total | Both NULL | Yes |
| Serve the first ticket through the staff route | Third ticket changes from 3 of 3 to 2 of 2 | 2 of 2 in status JSON and refresh text | Yes |
| Hold the remaining earlier ticket | Last ticket becomes 1 of 1 | 1 of 1 | Yes |
| Resume before expiry | Original arrival order returns | Earlier ticket 1 of 2, later ticket 2 of 2 | Yes |
| Earlier ticket leaves | Remaining ticket is 1 of 1 and next | HTML shows 1 of 1 and You're next! | Yes |

The existing `ahead` JSON key is derived from the window-function position for waiting tickets. Nonwaiting tickets return NULL for position, total and ahead. Temporary database fixtures were rolled back after verification. The browser refresh logic was checked in Node with mocked DOM and fetch responses.

## Staff reports

Part 4, sub-issue #11, covers FR-04, FR-07 and FR-13. `/staff/reports` shows three tables with captions. The daily summary covers today and the previous six Philippine calendar days. It groups tickets by their join day and counts their current outcomes.

```sql
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*) AS joined,
           COUNT(*) FILTER (WHERE status = 'served') AS served,
           COUNT(*) FILTER (WHERE status = 'no-show') AS no_show,
           COUNT(*) FILTER (WHERE status = 'left') AS left_queue
    FROM tickets
    WHERE (created_at AT TIME ZONE 'Asia/Manila')::date
          BETWEEN (now() AT TIME ZONE 'Asia/Manila')::date - 6
              AND (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY 1
)
SELECT day, joined, served, no_show, left_queue,
       ROUND(100.0 * served / joined, 1) AS served_pct
FROM daily
ORDER BY day DESC
```

Today's PC-type report keeps the date condition in the LEFT JOIN and counts ticket IDs so a type with zero tickets displays zero.

```sql
SELECT s.name, COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t ON t.service_id = s.id
      AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
          = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.id, s.name
ORDER BY tickets DESC, s.name, s.id
```

Ethan's report counts explicit departures before service using the day the customer left. The daily summary above associates each departure with the day its ticket joined. Both use the retained `left` status.

```sql
SELECT (t.left_at AT TIME ZONE 'Asia/Manila')::date AS day,
       s.name AS service, COUNT(*) AS departures
FROM tickets t
JOIN services s ON s.id = t.service_id
WHERE t.status = 'left'
  AND (t.left_at AT TIME ZONE 'Asia/Manila')::date
      BETWEEN (now() AT TIME ZONE 'Asia/Manila')::date - 6
          AND (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY 1, s.id, s.name
ORDER BY day DESC, s.name, s.id
```

The dashboard query now includes the following scalar subquery expression. It shows a Waiting long badge for a waiting ticket whose elapsed wait exceeds the average interval before a call. A NULL average produces no badge.

```sql
t.status = 'waiting' AND t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```

### Expected and actual totals

The expected results below were calculated from five joins: four Standard and one VIP, with two Standard tickets served after waits of two and four minutes and one Standard ticket leaving. A third PC type had no tickets. The checks created these tickets through Join, called and served two through the staff routes, and let one leave through its ticket route. Fixed fixture timestamps made the average reproducible. The report page rendered HTTP 200 with the resulting numbers.

| Query | Expected from fixture counts | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary for December 1, 2026 | Joined 5, served 2, no-show 0, left 1, served 40.0% | 5, 2, 0, 1, 40.0% | Yes |
| Today by PC type | Standard 4, VIP 1, empty type 0 | 4, 1, 0 | Yes |
| Average called wait | Standard (2 + 4) / 2 = 3 min; other types have no average | 3 min, NULL, NULL | Yes |
| Ethan's departure report | Standard 1 on the local departure day | Standard 1 on December 1, 2026 | Yes |
| Long-wait flag before any call | No average, no flags | NULL flags, no badge | Yes |
| Long-wait flag after calls | Waiting rows flagged when elapsed wait exceeds 3 min | Flags match the comparison | Yes |

Additional checks placed a VIP join one second before Manila midnight and its departure one second after midnight. The daily summary associated it with the previous join day, the departure report associated it with the current departure day, and today's PC-type counts stayed at 4, 1 and 0. An eight-day-old join was excluded from the daily summary. An empty database showed explanatory messages, and types with no called tickets displayed a dash for average wait. All test tables were created in an isolated PostgreSQL schema inside a transaction that was rolled back after verification.

### Re-check after the December 2 fix

The committed `app.py` was missing the import that web Call next needs, so the staff-route steps described above could not run on that version. After adding the import, five joins with two web calls and serves and one departure gave joined 5, served 2, no-show 0, left 1 and served 40.0%. Today by PC type showed Standard 4, VIP 1 and the empty type 0, and the departure report showed Standard 1.
