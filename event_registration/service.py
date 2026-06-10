from __future__ import annotations

from datetime import UTC, datetime
import sqlite3
from typing import Any

from .errors import BadRequest, Conflict, NotFound
from .store import Database


def utc_now() -> datetime:
    return datetime.now(UTC)


def parse_event_date(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise BadRequest("invalid_event_date", "event_date is required and must be an ISO-8601 date-time.")

    raw_value = value.strip()
    try:
        parsed = datetime.fromisoformat(raw_value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BadRequest("invalid_event_date", "event_date must be a valid ISO-8601 date-time.") from exc

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def isoformat_utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def normalize_user_name(value: str) -> str:
    return " ".join(value.strip().casefold().split())


def validate_event_payload(payload: dict[str, Any]) -> tuple[str, int, datetime]:
    name = payload.get("name")
    if not isinstance(name, str) or not name.strip():
        raise BadRequest("invalid_event_name", "name is required and cannot be blank.")

    total_seats = payload.get("total_seats")
    if not isinstance(total_seats, int) or isinstance(total_seats, bool) or total_seats <= 0:
        raise BadRequest("invalid_total_seats", "total_seats must be an integer greater than 0.")

    event_date = parse_event_date(payload.get("event_date"))
    if event_date <= utc_now():
        raise BadRequest("event_date_not_future", "event_date must be in the future.")

    return name.strip(), total_seats, event_date


def validate_registration_payload(payload: dict[str, Any]) -> tuple[str, str]:
    user_name = payload.get("user_name")
    if not isinstance(user_name, str) or not user_name.strip():
        raise BadRequest("invalid_user_name", "user_name is required and cannot be blank.")

    normalized = normalize_user_name(user_name)
    if not normalized:
        raise BadRequest("invalid_user_name", "user_name is required and cannot be blank.")

    return user_name.strip(), normalized


class EventService:
    def __init__(self, database: Database):
        self.database = database

    def create_event(self, payload: dict[str, Any]) -> dict[str, Any]:
        name, total_seats, event_date = validate_event_payload(payload)
        created_at = isoformat_utc(utc_now())

        try:
            with self.database.transaction() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO events (name, total_seats, event_date, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (name, total_seats, isoformat_utc(event_date), created_at),
                )
                event_id = cursor.lastrowid
        except sqlite3.IntegrityError as exc:
            raise Conflict("event_name_exists", "An event with this name already exists.") from exc

        return self.get_event(event_id)

    def list_events(self, upcoming_only: bool = False, sort_by: str | None = None) -> list[dict[str, Any]]:
        where = ""
        params: list[Any] = []
        if upcoming_only:
            where = "WHERE e.event_date > ?"
            params.append(isoformat_utc(utc_now()))

        order_by = "ORDER BY e.id ASC"
        if sort_by in ("date", "event_date"):
            order_by = "ORDER BY e.event_date ASC, e.id ASC"
        elif sort_by not in (None, "", "id"):
            raise BadRequest("unsupported_sort", "sort must be one of: id, date.")

        with self.database.connect() as connection:
            rows = connection.execute(
                f"""
                SELECT
                    e.id,
                    e.name,
                    e.total_seats,
                    e.event_date,
                    e.created_at,
                    COUNT(r.id) AS total_registrations
                FROM events e
                LEFT JOIN registrations r
                    ON r.event_id = e.id AND r.status = 'active'
                {where}
                GROUP BY e.id
                {order_by}
                """,
                params,
            ).fetchall()

        return [self._event_from_row(row) for row in rows]

    def get_event(self, event_id: int) -> dict[str, Any]:
        with self.database.connect() as connection:
            row = connection.execute(
                """
                SELECT
                    e.id,
                    e.name,
                    e.total_seats,
                    e.event_date,
                    e.created_at,
                    COUNT(r.id) AS total_registrations
                FROM events e
                LEFT JOIN registrations r
                    ON r.event_id = e.id AND r.status = 'active'
                WHERE e.id = ?
                GROUP BY e.id
                """,
                (event_id,),
            ).fetchone()

        if row is None:
            raise NotFound("event_not_found", "Event not found.")
        return self._event_from_row(row)

    def register_user(self, event_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        user_name, normalized_user_name = validate_registration_payload(payload)
        registered_at = isoformat_utc(utc_now())

        with self.database.transaction(immediate=True) as connection:
            event = connection.execute(
                "SELECT id, total_seats FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            if event is None:
                raise NotFound("event_not_found", "Event not found.")

            active_registration = connection.execute(
                """
                SELECT id, user_name, registered_at
                FROM registrations
                WHERE event_id = ? AND normalized_user_name = ? AND status = 'active'
                """,
                (event_id, normalized_user_name),
            ).fetchone()
            if active_registration is not None:
                raise Conflict("already_registered", "This user is already registered for the event.")

            active_count = connection.execute(
                """
                SELECT COUNT(*) AS count
                FROM registrations
                WHERE event_id = ? AND status = 'active'
                """,
                (event_id,),
            ).fetchone()["count"]
            if active_count >= event["total_seats"]:
                raise Conflict("event_full", "This event is full.")

            cursor = connection.execute(
                """
                INSERT INTO registrations (
                    event_id, user_name, normalized_user_name, status, registered_at
                )
                VALUES (?, ?, ?, 'active', ?)
                """,
                (event_id, user_name, normalized_user_name, registered_at),
            )

            return {
                "id": cursor.lastrowid,
                "event_id": event_id,
                "user_name": user_name,
                "status": "active",
                "registered_at": registered_at,
            }

    def list_active_registrations(self, event_id: int) -> list[dict[str, Any]]:
        self.get_event(event_id)
        with self.database.connect() as connection:
            rows = connection.execute(
                """
                SELECT id, event_id, user_name, status, registered_at
                FROM registrations
                WHERE event_id = ? AND status = 'active'
                ORDER BY registered_at ASC, id ASC
                """,
                (event_id,),
            ).fetchall()

        return [dict(row) for row in rows]

    def cancel_registration(self, event_id: int, user_name: str) -> dict[str, Any]:
        if not isinstance(user_name, str) or not user_name.strip():
            raise BadRequest("invalid_user_name", "user_name is required and cannot be blank.")

        normalized_user_name = normalize_user_name(user_name)
        cancelled_at = isoformat_utc(utc_now())

        with self.database.transaction(immediate=True) as connection:
            event = connection.execute("SELECT id FROM events WHERE id = ?", (event_id,)).fetchone()
            if event is None:
                raise NotFound("event_not_found", "Event not found.")

            registration = connection.execute(
                """
                SELECT id, user_name, registered_at
                FROM registrations
                WHERE event_id = ? AND normalized_user_name = ? AND status = 'active'
                """,
                (event_id, normalized_user_name),
            ).fetchone()
            if registration is None:
                raise NotFound("registration_not_found", "No active registration found for this user and event.")

            connection.execute(
                """
                UPDATE registrations
                SET status = 'cancelled', cancelled_at = ?
                WHERE id = ?
                """,
                (cancelled_at, registration["id"]),
            )

            return {
                "id": registration["id"],
                "event_id": event_id,
                "user_name": registration["user_name"],
                "status": "cancelled",
                "registered_at": registration["registered_at"],
                "cancelled_at": cancelled_at,
            }

    @staticmethod
    def _event_from_row(row: sqlite3.Row) -> dict[str, Any]:
        total_registrations = int(row["total_registrations"])
        total_seats = int(row["total_seats"])
        return {
            "id": row["id"],
            "name": row["name"],
            "total_seats": total_seats,
            "event_date": row["event_date"],
            "created_at": row["created_at"],
            "total_registrations": total_registrations,
            "available_seats": total_seats - total_registrations,
        }

