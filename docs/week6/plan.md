# Week 6 plan for Mito

This plan covers [issue #6](https://github.com/calvynddb/ccc181/issues/6) and its Part 1 sub-issue, [#8](https://github.com/calvynddb/ccc181/issues/8). Requirement IDs refer to [Mito requirements](../requirements.md). Mito stores PC types in `services`, PC inventory in `stations`, and each customer's nickname on their `tickets` row.

## Questions the app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting, called or on hold, with their nickname, PC type and assigned PC when present? | Ethan, staff | FR-04, FR-06 | JOIN tickets to services and LEFT JOIN stations in one queue query, with an optional PC-type filter |
| What number am I, out of how many waiting for my PC type? | Tsujie, customer | FR-02, FR-06 | `ROW_NUMBER()` and `COUNT(*) OVER`, partitioned by PC type and ordered by `created_at, id`, followed by a lookup of one ticket |
| How many customers joined, were served, became no-shows or left on each of the last seven days? | Ethan | FR-07, FR-13 | Filtered aggregates in a CTE, grouped by Manila date, with a decimal served percentage |
| How many tickets did each PC type receive today, and what was its average wait before a call? | Ethan | FR-04, FR-13 | LEFT JOIN from services to today's tickets, GROUP BY PC type and AVG of `called_at - created_at`, including types with zero tickets |
| Which customers have waited longer than the average completed wait before a call? | Ethan | FR-04 | Scalar subquery for average wait, used to flag waiting rows on the dashboard |
| How many customers leave before service, grouped by PC type and local day? | Ethan | FR-07, FR-13 | GROUP BY PC type and `left_at` in Asia/Manila, counting retained `left` tickets |
| Which matching free PC can I assign to the oldest waiting customer? | Ethan | FR-04, FR-05, FR-15 | Transaction locking the selected station and selecting the oldest waiting ticket with `FOR UPDATE SKIP LOCKED` |
| How many PCs of each type are free, and when was inventory last updated? | Tsujie | FR-03, FR-05 | LEFT JOIN and filtered counts of station states, with the latest station update timestamp |

Ethan's departure report comes from the Week 4 reflection. It counts explicit departures with status `left` using their departure date. No-shows appear separately in the daily summary. All day boundaries use Asia/Manila. Report totals will be checked against a small dataset counted by hand in `queries.md`.

## API endpoints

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

The station endpoints expose Mito's own resource. List responses use bounded `limit` and `offset` pagination, with stable ordering by name and ID for PC types, `created_at, id` for tickets, and station ID for PCs. Each resource has an explicit serializer. Timestamps use ISO 8601 with a timezone. API failures share `title`, numeric `status` and optional field-level `errors`, including API 404, 405 and 500 responses.

Ticket transitions preserve Mito's existing rules. Waiting tickets may be held or leave, held tickets may resume before expiry or leave, and called tickets may be served, marked no-show or leave. Expired holds become no-shows. Expired calls become no-shows and release the station. Call-next performs assignment and calling in one transaction shared by the web route and API. Queue position counts only waiting tickets of the same PC type, while resuming preserves the ticket's original arrival order.

Each endpoint will have a success and failure request with assertions in the exported API collection. Query-count checks, tied arrival times, reports with empty PC types, concurrent calls and before/after index plans will supply the database evidence. The endpoint reference will live in `../api.md` after implementation, using real responses.
