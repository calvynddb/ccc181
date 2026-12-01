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

## Competing calls through the shared operation

An isolated PostgreSQL database verified both requests after preloading the station state. Calls for the same PC produced one successful assignment and one station conflict. Calls for different PCs assigned two distinct tickets. The saved deadline was exactly 300 seconds past the call time. Unavailable-station and empty-queue paths rolled back.
