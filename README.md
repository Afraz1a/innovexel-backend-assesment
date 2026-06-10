# Event Registration System API

A RESTful API for managing events and user registrations, built with Python, FastAPI, and SQLite.

---

## Features

- Create events with seat limits and future dates
- Register users for events (with duplicate and overbooking protection)
- Cancel registrations (seat is freed immediately)
- List events with sorting and upcoming-only filtering
- Race condition safe via SQLite `BEGIN IMMEDIATE` transactions
- Two server backends: **FastAPI** and a raw **stdlib HTTP server**

---

## Project Structure

```
internship_assessment/
├── app.py                        # Entry point — runs the FastAPI server
├── data/
│   └── events.sqlite3            # Auto-created on first run
└── event_registration/
    ├── __init__.py
    ├── errors.py                 # ApiError, BadRequest, NotFound, Conflict
    ├── store.py                  # Database class (SQLite + schema)
    ├── service.py                # Business logic
    ├── fastapi_app.py            # FastAPI application factory
    ├── http_api.py               # Alternative stdlib HTTP server
    └── test_event_service.py     # Unit + concurrency tests
```

---

## Requirements

- Python 3.11+
- FastAPI
- Uvicorn

Install dependencies:

```bash
pip install fastapi uvicorn
```

---

## Running the Server

**Default settings** (host: `127.0.0.1`, port: `8000`, database: `data/events.sqlite3`):

```bash
python app.py
```

**Custom options:**

```bash
python app.py --host 0.0.0.0 --port 5000 --database db/myevents.sqlite3
```

| Argument | Default | Description |
|---|---|---|
| `--host` | `127.0.0.1` | Host to bind the server to |
| `--port` | `8000` | Port to bind the server to |
| `--database` | `data/events.sqlite3` | SQLite database file path |

Once running, visit:
- **Interactive API docs:** http://127.0.0.1:8000/docs
- **Alternative docs:** http://127.0.0.1:8000/redoc

---

## Running Tests

```bash
python -m pytest event_registration/test_event_service.py -v
```

Or with the standard library runner:

```bash
python -m unittest event_registration/test_event_service.py
```

---

## API Reference

### Health Check

```
GET /health
```

**Response `200`**
```json
{ "status": "ok" }
```

---

### Create Event

```
POST /events
```

**Request body:**
```json
{
  "name": "Tech Summit 2025",
  "total_seats": 100,
  "event_date": "2025-12-01T10:00:00Z"
}
```

**Response `201`**
```json
{
  "id": 1,
  "name": "Tech Summit 2025",
  "total_seats": 100,
  "event_date": "2025-12-01T10:00:00Z",
  "created_at": "2025-06-10T08:00:00Z",
  "total_registrations": 0,
  "available_seats": 100
}
```

**Errors:**

| Code | HTTP | Reason |
|---|---|---|
| `invalid_event_name` | 400 | Name is blank or missing |
| `invalid_total_seats` | 400 | Seats is 0 or negative |
| `invalid_event_date` | 400 | Date is not valid ISO-8601 |
| `event_date_not_future` | 400 | Date is not in the future |
| `event_name_exists` | 409 | An event with this name already exists |

---

### List Events

```
GET /events
GET /events?upcoming_only=true
GET /events?sort=date
GET /events?upcoming_only=true&sort=date
```

| Query Param | Type | Description |
|---|---|---|
| `upcoming_only` | bool | If `true`, only returns future events |
| `sort` | `id` \| `date` | Sort order (default: `id`) |

**Response `200`**
```json
{
  "events": [
    {
      "id": 1,
      "name": "Tech Summit 2025",
      "total_seats": 100,
      "event_date": "2025-12-01T10:00:00Z",
      "created_at": "2025-06-10T08:00:00Z",
      "total_registrations": 3,
      "available_seats": 97
    }
  ]
}
```

---

### Get Event

```
GET /events/{event_id}
```

**Response `200`** — same shape as a single event object above.

**Errors:**

| Code | HTTP | Reason |
|---|---|---|
| `event_not_found` | 404 | No event with this ID exists |

---

### Register User

```
POST /events/{event_id}/registrations
```

**Request body:**
```json
{
  "user_name": "Amina Khan"
}
```

**Response `201`**
```json
{
  "id": 1,
  "event_id": 1,
  "user_name": "Amina Khan",
  "status": "active",
  "registered_at": "2025-06-10T09:00:00Z"
}
```

**Errors:**

| Code | HTTP | Reason |
|---|---|---|
| `event_not_found` | 404 | Event does not exist |
| `already_registered` | 409 | User is already registered (case-insensitive match) |
| `event_full` | 409 | No available seats remaining |

> **Note:** User name matching is case-insensitive and whitespace-normalized. `"amina khan"`, `"Amina Khan"`, and `" AMINA  KHAN "` are treated as the same user.

---

### List Registrations

```
GET /events/{event_id}/registrations
```

**Response `200`**
```json
{
  "registrations": [
    {
      "id": 1,
      "event_id": 1,
      "user_name": "Amina Khan",
      "status": "active",
      "registered_at": "2025-06-10T09:00:00Z"
    }
  ]
}
```

Only **active** registrations are returned. Cancelled registrations are excluded.

---

### Cancel Registration

```
DELETE /events/{event_id}/registrations/{user_name}
```

**Response `200`**
```json
{
  "id": 1,
  "event_id": 1,
  "user_name": "Amina Khan",
  "status": "cancelled",
  "registered_at": "2025-06-10T09:00:00Z",
  "cancelled_at": "2025-06-10T11:00:00Z"
}
```

**Errors:**

| Code | HTTP | Reason |
|---|---|---|
| `event_not_found` | 404 | Event does not exist |
| `registration_not_found` | 404 | No active registration for this user |

---

## Error Response Format

All errors follow this consistent shape:

```json
{
  "error": {
    "code": "event_not_found",
    "message": "Event not found."
  }
}
```

---

## Design Notes

- **Race conditions** are prevented using SQLite `BEGIN IMMEDIATE` transactions when registering or cancelling, ensuring no two concurrent requests can overbook the last seat.
- **Seat count** is always computed live via `COUNT()` on active registrations — it is never stored or cached, so it is always accurate.
- **Username deduplication** uses a normalized form (lowercased, whitespace-collapsed) stored alongside the original, so display names are preserved while comparisons are case-insensitive.
- **WAL mode** is enabled on the SQLite database for better concurrent read performance.
