# Call-next concurrency

The web route and API use `assign_next_ticket` in `queue_actions.py`. The transaction locks the selected station, checks that its PC type matches and that it is free, then selects the oldest waiting ticket of that type using `FOR UPDATE SKIP LOCKED`. It commits the busy station, ticket assignment, called status, and five-minute deadline together.

## Two PostgreSQL sessions

Two independent connections used the same PC type with at least two waiting tickets, ordered by creation time and ID. Connection A locked the first ticket. Connection B tried the same query under a 300 ms lock timeout, rolled back after the timeout, and retried with `SKIP LOCKED`. Neither connection changed ticket data.

```text
Connection B FOR UPDATE timed out while A held the oldest ticket (55P03).
Connection B SKIP LOCKED returned a different ticket.
Releasing A restored the oldest ticket to the front.
```

For the café, two staff members could pick the same free PC while their dashboards still show it as available. The station lock serializes those requests. The second call rechecks the state after the first commits and sees the PC is busy. When the requests choose different PCs, the ticket lock keeps them from calling the same customer.

## Two psql terminals

The lock test was repeated on December 2, 2026 with two `psql` sessions, fed line by line from a script, on a temporary database. The output below is condensed: prompts are labelled A and B, and result tables are shown on one line.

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

## Customer actions during a call

A customer can press Leave or Hold while staff call the same ticket. Before the December 2 fix, the web route could overwrite the call and leave the PC busy. The web actions (Leave, Hold, Resume, Serve, No-show, Delete), PC type changes and deadline expiry now lock the ticket or station row first. In a test that ran call-next in the middle of Leave and of Hold, call-next skipped the locked ticket and the PC stayed free.

The same fix added the missing `assign_next_ticket` import in `app.py`. Without it the web Call next button returned a server error, although the API worked.

## Competing calls through the shared operation

An isolated PostgreSQL database verified both requests after preloading the station state. Calls for the same PC produced one successful assignment and one station conflict. Calls for different PCs assigned two distinct tickets. The saved deadline was exactly 300 seconds past the call time. Unavailable-station and empty-queue paths rolled back.
