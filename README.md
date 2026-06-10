# Event Registration System API

FastAPI implementation for the Innovaxel backend assessment. It uses SQLite for persistence and transaction-backed registration so concurrent requests cannot overbook an event.


## Features

- Create events with unique names, positive seat counts, and future dates.
- Register users for events while preventing duplicate active registrations.
- Reject registrations when an event is full.
- List events with available seats and active registration counts.
- Sort events by date and filter upcoming events.
- Cancel registrations and make seats available again.
- Persist data between runs in a local SQLite database.

## Run

```bash
python3 app.py
```

The API starts at `http://127.0.0.1:8000` and stores data in `data/events.sqlite3`.

You can choose a different port or database:

```bash
python3 app.py --port 8080 --database data/dev.sqlite3
```

## API Endpoints

### Health Check

```http
GET /health
```

### Create Event

```http
POST /events
Content-Type: application/json

{
  "name": "Backend Workshop",
  "total_seats": 25,
  "event_date": "2026-07-01T10:00:00Z"
}
```

### View Events

```http
GET /events
GET /events?sort=date
GET /events?sort=date&upcoming_only=true
```

### View One Event

```http
GET /events/1
```

### Register User

```http
POST /events/1/registrations
Content-Type: application/json

{
  "user_name": "Amina Khan"
}
```

### View Active Registrations

```http
GET /events/1/registrations
```

### Cancel Registration

URL-encode names that contain spaces.

```http
DELETE /events/1/registrations/Amina%20Khan
```

## Error Format

Errors are returned with a clear status code and JSON body:

```json
{
  "error": {
    "code": "event_full",
    "message": "This event is full."
  }
}
```

## Correctness Notes

- Event names are unique case-insensitively through a SQLite unique constraint.
- Active registrations are unique by event and normalized user name.
- Registration and cancellation use `BEGIN IMMEDIATE` transactions, so seat counts remain correct under concurrent requests.
- Cancelled registrations are retained for history but excluded from active counts and active registration lists.

## Tests

```bash
python3 -m unittest discover -s tests
```

