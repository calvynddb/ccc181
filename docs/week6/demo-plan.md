# Mito Week 6 demonstration

## Prepare the demonstration

The demo runs at `http://127.0.0.1:5001` with synthetic data in its own PostgreSQL database. Start Docker Desktop, then run this command from the repository root with the virtual environment available.

```powershell
.\.venv\Scripts\python.exe scripts/prepare_demo.py
```

The script applies the migrations, seeds the PCs and report history, and starts Flask. It also writes the Postman collection and the current database and ticket details into the ignored `tmp/demo/` folder. Each launch creates a fresh demo database. Stop the previous demo with Ctrl+C before launching another one. The database is retained after stopping so its rows can be inspected.

Use these prepared items for the walkthrough.

| Item | Open before the timer starts |
| --- | --- |
| Customer flow | `http://127.0.0.1:5001/join` at phone width |
| Staff actions | `http://127.0.0.1:5001/staff?service_id=2` for VIP PCs |
| Reports | `http://127.0.0.1:5001/staff/reports` |
| Database diagram | `docs/week4/erd.png` |
| PostgreSQL row | The command printed by the demo script, using its generated database name |
| API requests | Import `tmp/demo/mito-demo.postman_collection.json` into Postman and open Run |
| Query and index evidence | `docs/week6/queries.md` and `docs/week6/performance.md` |
| Code | `assign_next_ticket` in `queue_actions.py` |
| Process | Issue #6, its sub-issues, and pull request #18 |
| Fallback | The images in `docs/week6/screenshots/` |

The web flow uses **VIP PCs** and free **PC-09**. There are no waiting VIP tickets initially, so the new ticket is first in that queue. The Standard queue already has Dana and Eli to show a position of two out of two using the example ticket URL printed by the script. Earlier served, departed and no-show tickets make the Reports page useful immediately.

The Postman collection uses **API demo PCs** and **PC-90**, which are reserved for the API part. Keep web joins in Standard or VIP so the collection can create and call its own ticket in the empty API queue. The imported demo collection already points to port 5001.

## Seven-minute initial presentation

| Time | Show | Explain |
| --- | --- | --- |
| 0:00–1:00 | Home page and MVP | Tsujie checks PC availability and joins without waiting at the counter. Ethan assigns a matching free PC. |
| 1:00–3:00 | Join on a phone-width screen, open My place, then call and serve from Staff | Join **VIP PCs** with a nickname. Show the new ticket's position, switch to the VIP staff tab, choose **PC-09** and Call next, then return to My place to show the five-minute deadline before serving the ticket. |
| 3:00–4:00 | ERD, one ticket in PostgreSQL, and Staff Reports | Trace the PC type and optional station foreign keys. Show today's counts and departures by PC type. |
| 4:00–6:00 | API collection and one validation failure | Run all 25 requests in the prepared **Mito initial demonstration** collection. Show its passing results, then open **Reject invalid ticket fields** and send it again to show HTTP 422 and the field errors. |
| 6:00–7:00 | Call-next transaction and GitHub issue | Follow the selected station and oldest waiting ticket through the two locks to the commit. Show the branch and pull request #18. |

Keep the demo server running while presenting. The Reports page updates as the live flow changes ticket status, so its current totals can differ from the saved screenshots. If a live service or the network fails, use the prepared screenshots of My place, Staff, Reports and the Postman results and explain the saved example.

## Questions to rehearse

- **Data.** A ticket belongs to a PC type and can reference a station after assignment. Foreign keys preserve those relationships. Deleting a called ticket releases the assigned PC.
- **Queries.** The staff list joins tickets to PC types and uses a left join for the optional station. The queue-position query ranks waiting tickets per PC type using arrival time and ticket ID. Point out the index scan and actual timing in the measured plan.
- **Concurrency.** The transaction locks the selected PC before claiming a ticket. A competing request for that PC waits and rechecks availability. Requests for other PCs skip a ticket another transaction already locked.
- **HTTP.** PATCH applies a status change to an existing ticket. A valid transition request that conflicts with the ticket's current status returns 409. Invalid field values return 422.
- **Validation.** Flask checks request values before writing. PostgreSQL constraints protect stored data even when a client bypasses the form.
- **Workflow.** Show issue #6, its checkpoints, the feature branch, and pull request #18.

Rehearse with a seven-minute timer and verify the live demo data before presenting.

## December 16 final demonstration

Allow two to three additional minutes for the Flutter client. Show it joining through the same API and reading the resulting ticket position. Include fixes from the December 2 feedback.
