# Mito Week 6 demonstration

## December 2 initial presentation

| Time | Show | Explain |
| --- | --- | --- |
| 0:00–1:00 | Home page and MVP | Tsujie checks PC availability and joins without waiting at the counter. Ethan assigns a matching free PC. |
| 1:00–3:00 | Join on a phone-width screen, open My place, then call and serve from Staff | Select Standard or VIP, show the ticket position, choose a free PC, and point out the five-minute deadline before serving. |
| 3:00–4:00 | ERD, one ticket in PostgreSQL, and Staff Reports | Trace the PC type and optional station foreign keys. Show today's counts and departures by PC type. |
| 4:00–6:00 | API collection and one validation failure | Run the Mito collection and send a ticket request with an invalid PC type. Show the field error and HTTP 422. |
| 6:00–7:00 | Call-next transaction and GitHub issue | Follow the selected station and oldest waiting ticket through the two locks to the commit. Show the branch and the pull request when available. |

Start Docker and Flask, apply migrations, and seed a dedicated demo database before presenting. Prepare a free station and a waiting ticket for the web flow. Keep screenshots of My place, Staff, Reports, and the collection results ready if a live service or the network fails.

## Questions to rehearse

- **Data.** A ticket belongs to a PC type and can reference a station after assignment. Foreign keys preserve those relationships. Deleting a called ticket releases the assigned PC.
- **Queries.** The staff list joins tickets to PC types and uses a left join for the optional station. The queue-position query ranks waiting tickets per PC type using arrival time and ticket ID. Point out the index scan and actual timing in the measured plan.
- **Concurrency.** The transaction locks the selected PC before claiming a ticket. A competing request for that PC waits and rechecks availability. Requests for other PCs skip a ticket another transaction already locked.
- **HTTP.** PATCH applies a status change to an existing ticket. A valid transition request that conflicts with the ticket's current status returns 409. Invalid field values return 422.
- **Validation.** Flask checks request values before writing. PostgreSQL constraints protect stored data even when a client bypasses the form.
- **Workflow.** Show issue #6, its checkpoints, the feature branch, and the pull request once it is published.

Rehearse with a seven-minute timer and verify the live demo data before presenting.

## December 16 final demonstration

Allow two to three additional minutes for the Flutter client. Show it joining through the same API and reading the resulting ticket position. Include fixes from the December 2 feedback.
