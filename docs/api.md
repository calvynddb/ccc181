# Mito API

Use `http://127.0.0.1:5000/api/v1` when Flask runs locally. Send JSON request bodies with `Content-Type: application/json`. This reference records real responses from an isolated PostgreSQL test run. IDs and timestamps vary with data.

The current coursework API has public staff operations. Staff authentication is tracked in [issue #4](https://github.com/calvynddb/ccc181/issues/4).

## Endpoint summary

| Method and path | Purpose | Success | Errors | Requirements |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active PC types and availability | 200 | 400 | FR-01, FR-03, FR-08 |
| `GET /api/v1/tickets` | List filtered, paged tickets | 200 | 400 | FR-04 |
| `POST /api/v1/tickets` | Join the queue | 201 and Location | 400, 422 | FR-01, NFR-02, NFR-06 |
| `GET /api/v1/tickets/{id}` | Read a ticket and its position | 200 | 404 | FR-02, FR-06, FR-15 |
| `PATCH /api/v1/tickets/{id}` | Change ticket status | 200 | 400, 404, 409, 422 | FR-04, FR-06, FR-07, FR-15 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-09 |
| `POST /api/v1/services/{id}/call-next` | Call next onto a matching PC | 200 | 400, 404, 409, 422 | FR-04, FR-05, FR-15 |
| `GET /api/v1/stations` | List PC stations | 200 | 400 | FR-03, FR-05 |
| `PATCH /api/v1/stations/{id}` | Change a station's state | 200 | 400, 404, 409, 422 | FR-03, FR-05 |

## Shared response rules

List responses contain `items`, `total`, `limit` and `offset`. The default limit is 20, the accepted range is 1–100, and offset is an integer from 0 to 2147483647. Invalid, duplicate or unknown query parameters return 400. Lists have stable ordering by PC type name and ID, ticket creation time and ID, or station ID.

Errors contain `title` and numeric `status`, with an `errors` object when specific fields need correction. Malformed JSON and non-JSON bodies return 400. A parsed body that is not an object returns 422. Missing resources and unknown API URLs return 404, unsupported methods return 405, and internal errors return a generic 500 response. The server logs internal failures and rolls back the database transaction.

The server processes expired holds and calls before requests. An expired hold becomes a no-show. An expired call becomes a no-show and releases its PC. Customer phone numbers are excluded from API responses.

## GET /api/v1/services

List active PC types and their free-PC counts.

Optional query parameters are `limit` and `offset`.

### Success example

`GET /api/v1/services`

HTTP 200

```json
{
  "items": [
    {
      "active": true,
      "id": 1,
      "name": "Standard PCs",
      "open_pcs": 1,
      "updated_at": "2026-12-01T11:41:34.542685+00:00"
    },
    {
      "active": true,
      "id": 2,
      "name": "VIP PCs",
      "open_pcs": 1,
      "updated_at": "2026-12-01T11:41:33.639481+00:00"
    }
  ],
  "limit": 20,
  "offset": 0,
  "total": 2
}
```

### Error example

`GET /api/v1/services?limit=0`

HTTP 400

```json
{
  "errors": {
    "limit": "Use an integer from 1 to 100."
  },
  "status": 400,
  "title": "Invalid query parameters."
}
```

## GET /api/v1/tickets

List tickets for the selected status and optional PC type.

Optional query parameters are `status` (defaults to `waiting`), positive integer `service_id`, `limit` and `offset`. An unknown PC type produces an empty list.

### Success example

`GET /api/v1/tickets?status=waiting&limit=2`

HTTP 200

```json
{
  "items": [
    {
      "called_at": null,
      "claim_until": null,
      "created_at": "2026-12-01T11:41:34.615224+00:00",
      "held_until": null,
      "hold_expired": false,
      "id": 13,
      "in_line": 1,
      "left_at": null,
      "nickname": "Ana",
      "position": 1,
      "service": "Standard PCs",
      "service_id": 1,
      "station_id": null,
      "status": "waiting"
    }
  ],
  "limit": 2,
  "offset": 0,
  "total": 1
}
```

### Error example

`GET /api/v1/tickets?status=broken`

HTTP 400

```json
{
  "errors": {
    "status": "Choose a valid status."
  },
  "status": 400,
  "title": "Invalid query parameters."
}
```

## POST /api/v1/tickets

Join the queue for an active PC type.

The JSON object requires `nickname` (trimmed string, 1–24 characters, excluding NUL and invalid Unicode) and `service_id` (positive integer). Optional `phone` accepts null, a blank string, or up to 32 characters drawn from digits, spaces, plus, parentheses, dots and hyphens, containing 7–15 digits. Unknown fields produce 422.

### Success example

`POST /api/v1/tickets`

Request body

```json
{
  "nickname": "Ana",
  "service_id": 1
}
```

HTTP 201

`Location: /api/v1/tickets/13`

```json
{
  "called_at": null,
  "claim_until": null,
  "created_at": "2026-12-01T11:41:34.615224+00:00",
  "held_until": null,
  "hold_expired": false,
  "id": 13,
  "in_line": 1,
  "left_at": null,
  "nickname": "Ana",
  "position": 1,
  "service": "Standard PCs",
  "service_id": 1,
  "station_id": null,
  "status": "waiting"
}
```

### Error example

`POST /api/v1/tickets`

Request body

```json
{
  "nickname": "",
  "service_id": false
}
```

HTTP 422

```json
{
  "errors": {
    "nickname": "Enter a nickname of 1 to 24 characters.",
    "service_id": "Choose an active PC type."
  },
  "status": 422,
  "title": "Invalid ticket."
}
```

## GET /api/v1/tickets/{id}

Read one ticket, its waiting position and its deadlines.

The path `id` is the ticket's integer ID. `position` and `in_line` are null when it is outside the waiting line. ISO timestamps include their timezone.

### Success example

`GET /api/v1/tickets/13`

HTTP 200

```json
{
  "called_at": null,
  "claim_until": null,
  "created_at": "2026-12-01T11:41:34.615224+00:00",
  "held_until": null,
  "hold_expired": false,
  "id": 13,
  "in_line": 1,
  "left_at": null,
  "nickname": "Ana",
  "position": 1,
  "service": "Standard PCs",
  "service_id": 1,
  "station_id": null,
  "status": "waiting"
}
```

### Error example

`GET /api/v1/tickets/2147483647`

HTTP 404

```json
{
  "status": 404,
  "title": "Not Found"
}
```

## PATCH /api/v1/tickets/{id}

Apply a permitted ticket status change.

The path `id` identifies the ticket. The JSON object requires `status`. Waiting tickets can move to `on-hold` or `left`. Held tickets can resume to `waiting` before expiry or move to `left`. Called tickets can move to `served`, `no-show` or `left`. The server sets the ten-minute hold deadline and departure timestamp, and releases the called PC on no-show or departure. Call-next performs the `called` transition. Disallowed transitions return 409. Unknown status values or fields return 422.

### Success example

`PATCH /api/v1/tickets/13`

Request body

```json
{
  "status": "on-hold"
}
```

HTTP 200

```json
{
  "called_at": null,
  "claim_until": null,
  "created_at": "2026-12-01T11:41:34.615224+00:00",
  "held_until": "2026-12-01T11:51:34.715836+00:00",
  "hold_expired": false,
  "id": 13,
  "in_line": null,
  "left_at": null,
  "nickname": "Ana",
  "position": null,
  "service": "Standard PCs",
  "service_id": 1,
  "station_id": null,
  "status": "on-hold"
}
```

### Error example

`PATCH /api/v1/tickets/13`

Request body

```json
{
  "status": "served"
}
```

HTTP 409

```json
{
  "status": 409,
  "title": "Cannot go from on-hold to served."
}
```

## DELETE /api/v1/tickets/{id}

Permanently remove a mistaken ticket.

The path `id` identifies the ticket. A called ticket's assigned PC is released. A successful response has an empty body. Repeating the request returns 404.

### Success example

`DELETE /api/v1/tickets/13`

HTTP 204

Empty response body.

### Error example

`DELETE /api/v1/tickets/13`

HTTP 404

```json
{
  "status": 404,
  "title": "Not Found"
}
```

## POST /api/v1/services/{id}/call-next

Call the oldest waiting ticket onto the staff-selected matching PC.

The path `id` identifies the PC type. The JSON object requires `station_id` in `PC-05` format. A missing type or PC returns 404. A busy or mismatched PC, or an empty waiting line, returns 409. Invalid fields return 422. The shared transaction locks the PC and uses `FOR UPDATE SKIP LOCKED` for the ticket, then stores the assignment and five-minute call deadline together.

### Success example

`POST /api/v1/services/1/call-next`

Request body

```json
{
  "station_id": "PC-90"
}
```

HTTP 200

```json
{
  "called_at": "2026-12-01T11:41:34.778488+00:00",
  "claim_until": "2026-12-01T11:46:34.778488+00:00",
  "created_at": "2026-12-01T11:41:34.615224+00:00",
  "held_until": null,
  "hold_expired": false,
  "id": 13,
  "in_line": null,
  "left_at": null,
  "nickname": "Ana",
  "position": null,
  "service": "Standard PCs",
  "service_id": 1,
  "station_id": "PC-90",
  "status": "called"
}
```

### Error example

`POST /api/v1/services/1/call-next`

Request body

```json
{
  "station_id": "PC-90"
}
```

HTTP 409

```json
{
  "status": 409,
  "title": "Choose a free PC of this type."
}
```

## GET /api/v1/stations

List PC stations with their current availability.

Optional query parameters are positive integer `service_id`, `status` (`free` or `busy`), `limit` and `offset`.

### Success example

`GET /api/v1/stations?status=busy`

HTTP 200

```json
{
  "items": [
    {
      "id": "PC-90",
      "service": "Standard PCs",
      "service_id": 1,
      "status": "busy",
      "updated_at": "2026-12-01T11:41:34.765647+00:00"
    }
  ],
  "limit": 20,
  "offset": 0,
  "total": 1
}
```

### Error example

`GET /api/v1/stations?status=broken`

HTTP 400

```json
{
  "errors": {
    "status": "Choose a valid status."
  },
  "status": 400,
  "title": "Invalid query parameters."
}
```

## PATCH /api/v1/stations/{id}

Set a station's free or busy state.

The path `id` is the station ID, such as `PC-90`. The JSON object requires `status` (`free` or `busy`). Changing state updates `updated_at`. Freeing a PC with an active called ticket returns 409. Invalid fields return 422.

### Success example

`PATCH /api/v1/stations/PC-90`

Request body

```json
{
  "status": "free"
}
```

HTTP 200

```json
{
  "id": "PC-90",
  "service": "Standard PCs",
  "service_id": 1,
  "status": "free",
  "updated_at": "2026-12-01T11:41:34.905125+00:00"
}
```

### Error example

`PATCH /api/v1/stations/PC-90`

Request body

```json
{
  "status": "broken"
}
```

HTTP 422

```json
{
  "errors": {
    "status": "Choose free or busy."
  },
  "status": 422,
  "title": "Invalid station."
}
```

## Run the collection

Import [the Mito Postman collection](week6/mito.postman_collection.json) and set its `base_url` variable to the local server. Run all requests in order against a dedicated clean demo database seeded with active PC types and a free matching station. The waiting queue must start empty so the call-next step selects the ticket created by the collection.

The collection creates a ticket, reads it, holds and resumes it, calls and serves it, deletes it, checks the 404, and frees its PC. Every endpoint has success and failure assertions. Additional requests verify malformed JSON, invalid fields, an assigned-PC conflict, unknown routes and wrong methods.

In the Postman desktop app, open the Mito collection, choose Run, select all 25 requests and start one local functional iteration. The verified Collection Runner run completed with 56 passed assertions, zero failures and zero errors. See the [Postman results screenshot](week6/screenshots/collection-runner.png).
