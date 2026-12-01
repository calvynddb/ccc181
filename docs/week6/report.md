# Week 6 report: Mito queries, reports and REST API

## Title details

- **App:** Mito
- **Setting:** Internet cafés such as Arena
- **Student:** Calvyn Kent L. Adeva
- **Student ID:** 2024-0064
- **Section:** CS3B
- **Date:** December 2, 2026
- **Pull request:** https://github.com/calvynddb/ccc181/pull/18

## Plan

I extended Mito's queries to track positions separately for Standard and VIP PCs, help staff assign a matching free PC, and give Ethan a daily view of use and departures. The API maps the same operations to versioned JSON endpoints and exposes station availability. See the [query and endpoint plan](plan.md) and [API reference](../api.md).

## Queries

| Query | Where it appears | Requirement |
| --- | --- | --- |
| Ticket, PC type, and station join | Staff queue and Call next card | FR-04 |
| Position and count windows | My place and ticket detail API | FR-02, FR-06 |
| Daily summary CTE | Staff Reports | FR-07, FR-13 |
| PC types with a left join to today's tickets | Staff Reports | FR-04, FR-13 |
| Average call-wait scalar subquery | Staff queue waiting-long badge | FR-04 |
| Departures grouped by PC type and day | Ethan's table on Staff Reports | FR-07, FR-13 |

The [query evidence](queries.md) includes the SQL and explains the bound filters, tie-breaking order, and Manila calendar dates.

![Staff queue and Waiting long badge](screenshots/staff-dashboard.png)

Call next appears below the queue heading, with Standard and VIP controls side by side on wider screens. Deleting a mistaken ticket opens an in-app confirmation dialog. Manage PC types also lets staff change the number of PCs; reductions remove only free PCs without ticket history.

![In-app confirmation before deleting a ticket](screenshots/delete-confirmation.png)

![PC counts on Manage PC types](screenshots/manage-pc-types.png)

![My place showing position 2 of 3](screenshots/my-place.png)

![Reports with daily, PC type and departure totals](screenshots/reports.png)

The screenshots use a separate seven-ticket demonstration fixture with two served customers and one departure, giving 28.6% served. The expected-versus-actual table below uses the five-ticket verification fixture, which gives 40.0% served.

### Staff queue join

For FR-04, the staff queue combines each ticket with its PC type and optional assigned station. Bound parameters apply the selected PC-type filter, and ticket ID breaks ties in arrival time. The staff screenshot above shows this joined list.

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

### Position per PC type

For FR-02 and FR-06, I rank waiting tickets within each PC type before selecting the requested ticket. My place above shows position 2 of 3. Held and completed tickets are excluded from the waiting count.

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

### Daily summary

For FR-07 and FR-13, Reports groups joins by Manila date and counts the current served, no-show and departure states. The CTE calculates each day's counts before the outer query calculates a decimal served percentage.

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

### Today by PC type

For FR-04 and FR-13, the second Reports table includes every PC type, even one with zero tickets. The date condition stays in the join so an empty PC type remains visible. Average wait uses tickets that have a call time.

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

### Departures by type

For Ethan's FR-13 report, I group customers who explicitly left by PC type and their departure day in Manila. This uses the departure timestamp because a customer can join before midnight and leave after it.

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

### Long-wait flag

For FR-04, the scalar subquery supplies the average elapsed time before a call. The staff screenshot's Waiting long badge identifies waiting tickets above that average. Before any call exists, the average is NULL and the badge stays absent.

```sql
t.status = 'waiting' AND t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```

## Correctness

| Check | Expected | Actual |
| --- | --- | --- |
| Five joins with two served and one departure | 5 joined, 2 served, 1 left, 40.0% served | 5 joined, 2 served, 1 left, 40.0% served |
| Today's tickets by type | Standard 4, VIP 1, empty type 0 | Standard 4, VIP 1, empty type 0 |
| Average completed wait | Standard 3 minutes, VIP and empty type have no completed waits | Standard 3 minutes, VIP and empty type show a dash |

The full [expected-versus-actual checks](queries.md) include tied arrival times, an empty database, and the Manila midnight boundary.

## Concurrency

With the oldest ticket locked in connection A, connection B timed out under plain FOR UPDATE and took the next unlocked ticket under SKIP LOCKED. When two staff choose the same PC, the station row lock lets one call succeed and the second request sees the station is busy. See the [two-connection output and competing assignment results](concurrency.md).

The same test in two `psql` sessions, condensed:

```text
-- Plain FOR UPDATE
A=# BEGIN;
A=# SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting' ORDER BY created_at, id LIMIT 1 FOR UPDATE;
 id = 2
B=# BEGIN;
B=# SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting' ORDER BY created_at, id LIMIT 1 FOR UPDATE;
 (no result after 3 seconds: B is waiting for A)
A=# COMMIT;
 id = 2   <- B continues and returns its result

-- FOR UPDATE SKIP LOCKED
A=# BEGIN;
A=# SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting' ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED;
 id = 2
B=# BEGIN;
B=# SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting' ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED;
 id = 3   <- returned at once, while A still holds ticket 2
```

In Mito's setting, a customer pressing Leave or Hold at the moment staff call them was a second race. These web actions now lock the ticket row, so one request finishes before the other can change it. Staff also cannot free a PC while its called ticket is active.

On the Staff page, the All PC types view offers one Call next button per waiting PC type, so a full Standard queue does not block calling a VIP customer.

## Performance

The measured waiting-ticket ID lookup by PC type returned the same 10,000 ordered IDs in both runs on a 200,000-ticket fixture. A sequential scan and sort took 23.295 ms. After the migration, an index-only scan took 2.046 ms. The [full plans and fixture](performance.md) document that single controlled measurement and the migration rebuild checks. It measures the waiting-ticket lookup independently of the full dashboard request.

### Before indexing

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

### After indexing

```text
Index Only Scan using ix_tickets_waiting on tickets  (cost=0.29..377.40 rows=9892 width=12) (actual time=0.027..1.499 rows=10000 loops=1)
  Index Cond: (service_id = 2)
  Heap Fetches: 0
Planning Time: 0.130 ms
Execution Time: 2.046 ms
```

## API

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active PC types with open-PC counts and inventory update times | 200 | 400 for invalid query parameters | FR-01, FR-03, FR-08 |
| `GET /api/v1/tickets?status=waiting` | List tickets with optional PC-type filter and pagination | 200 | 400 for invalid filters or pagination | FR-04 |
| `POST /api/v1/tickets` | Join with a nickname, optional phone number and active PC type | 201 with Location | 400 for malformed or non-JSON body, 422 for invalid fields | FR-01, NFR-02, NFR-06 |
| `GET /api/v1/tickets/{id}` | Read one ticket with status, position, total waiting, assigned PC and hold/call deadlines | 200 | 404 | FR-02, FR-06, FR-15 |
| `PATCH /api/v1/tickets/{id}` | Change status through permitted hold, resume, leave, serve and no-show transitions | 200 | 400, 404, 409 for a conflicting transition, 422 for invalid fields | FR-04, FR-06, FR-07, FR-15 |
| `DELETE /api/v1/tickets/{id}` | Permanently remove a mistaken ticket and release its PC if it is currently called | 204 with empty body | 404 | FR-09 |
| `POST /api/v1/services/{id}/call-next` | Assign the staff-selected matching free `station_id` to the oldest waiting ticket and set its five-minute response deadline | 200 | 400, 404 for missing PC type or station, 409 for an empty queue or unavailable/mismatched station, 422 for invalid fields | FR-04, FR-05, FR-15 |
| `GET /api/v1/stations` | List PC stations, optionally filtered by PC type and free/busy status | 200 | 400 for invalid filters or pagination | FR-03, FR-05 |
| `PATCH /api/v1/stations/{id}` | Set a station's free/busy state and update its availability timestamp | 200 | 400, 404, 409 for a conflicting active assignment, 422 for invalid fields | FR-03, FR-05 |

The [API reference](../api.md) includes request parameters and captured success and error examples.

![Successful JSON ticket response](screenshots/api-success.png)

![JSON error response](screenshots/api-error.png)

## Tests

I ran the [Mito collection](mito.postman_collection.json) in the Postman desktop Collection Runner against an isolated PostgreSQL fixture on December 6, 2026. All 25 requests completed with 56 passed assertions, zero failures and zero errors. Each of the nine endpoints has a success and failure request. The screenshot below shows the completed Postman run, which took 7.372 seconds.

![Postman Collection Runner with 56 passed assertions and zero failures](screenshots/collection-runner.png)

## Reflection

The most difficult part for me was reasoning about concurrent PC assignment. I had to follow both the waiting ticket and the selected station through one transaction, because either resource could be claimed by another request. The staff-page toggle issue also made the problem easier to understand. Even with the API checks in place, another route could change station availability, so I needed to consider how the same data was used across the app. Before Flutter uses the API, I would add stable error codes for an unavailable PC and an empty queue so the mobile screen can give the right recovery action.

Checking positions and report totals was another challenge for me because a plausible result was easy to accept without checking it. I had to think about equal arrival times, separate Standard and VIP lines, and Manila dates. The small five-ticket example helped me connect the SQL to numbers I could calculate by hand. I would add a report endpoint for departures by PC type and day so a future Flutter staff view could request the same information as the web Reports page.

I also found API validation difficult because a client can send values that the HTML form would normally prevent. I had to distinguish malformed JSON, invalid fields, missing records and conflicting status changes. The consistent response shape makes those cases easier to follow, but I would extend the same stable error codes to validation and transition errors so Flutter can handle them without relying on the exact wording of the title.

Finally, proving that the index helped took more thought than adding the index itself. The small development queue already felt fast, so I needed enough data and the query plans to see the difference. Comparing the same ordered ticket IDs gave me a way to check correctness alongside execution time. I would also add a station-ID filter to the ticket list, because a staff screen focused on one PC should be able to request its relevant tickets directly.

## Declaration

ChatGPT Codex assisted with implementation, PostgreSQL verification, API collection tests and documentation. Claude Code helped simplify the on-screen wording and retake the app screenshots, and to find and fix bugs, including a missing import that broke the web Call next button, unlocked web actions and unhandled invalid input.
