from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import tempfile
import unittest

from event_registration.errors import BadRequest, Conflict, NotFound
from event_registration.service import EventService, isoformat_utc
from event_registration.store import Database


def future_date(days: int = 1) -> str:
    return isoformat_utc(datetime.now(UTC) + timedelta(days=days))


class EventServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.database = Database(f"{self.tempdir.name}/events.sqlite3")
        self.service = EventService(self.database)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def create_event(self, name: str = "Launch Day", total_seats: int = 2) -> dict[str, object]:
        return self.service.create_event(
            {"name": name, "total_seats": total_seats, "event_date": future_date()}
        )

    def test_create_event_validates_required_rules(self) -> None:
        event = self.create_event()

        self.assertEqual(event["name"], "Launch Day")
        self.assertEqual(event["total_seats"], 2)
        self.assertEqual(event["available_seats"], 2)

        with self.assertRaises(Conflict):
            self.service.create_event({"name": "launch day", "total_seats": 5, "event_date": future_date()})

        with self.assertRaises(BadRequest):
            self.service.create_event({"name": "Past Event", "total_seats": 1, "event_date": "2020-01-01T00:00:00Z"})

        with self.assertRaises(BadRequest):
            self.service.create_event({"name": "No Seats", "total_seats": 0, "event_date": future_date()})

    def test_register_user_prevents_duplicates_and_overbooking(self) -> None:
        event = self.create_event(total_seats=1)

        registration = self.service.register_user(event["id"], {"user_name": "Amina Khan"})
        self.assertEqual(registration["status"], "active")

        with self.assertRaises(Conflict):
            self.service.register_user(event["id"], {"user_name": " amina  khan "})

        with self.assertRaises(Conflict):
            self.service.register_user(event["id"], {"user_name": "Bilal"})

        updated_event = self.service.get_event(event["id"])
        self.assertEqual(updated_event["total_registrations"], 1)
        self.assertEqual(updated_event["available_seats"], 0)

    def test_cancel_registration_frees_seat_and_hides_cancelled_user(self) -> None:
        event = self.create_event(total_seats=1)
        self.service.register_user(event["id"], {"user_name": "Amina"})

        cancellation = self.service.cancel_registration(event["id"], "Amina")
        self.assertEqual(cancellation["status"], "cancelled")

        updated_event = self.service.get_event(event["id"])
        self.assertEqual(updated_event["available_seats"], 1)
        self.assertEqual(updated_event["total_registrations"], 0)
        self.assertEqual(self.service.list_active_registrations(event["id"]), [])

        self.service.register_user(event["id"], {"user_name": "Amina"})
        self.assertEqual(self.service.get_event(event["id"])["total_registrations"], 1)

    def test_list_events_can_sort_and_filter_upcoming(self) -> None:
        later = self.service.create_event(
            {"name": "Later", "total_seats": 5, "event_date": future_date(5)}
        )
        sooner = self.service.create_event(
            {"name": "Sooner", "total_seats": 5, "event_date": future_date(1)}
        )

        events = self.service.list_events(upcoming_only=True, sort_by="date")
        self.assertEqual([event["id"] for event in events], [sooner["id"], later["id"]])

    def test_cancel_missing_registration_returns_not_found(self) -> None:
        event = self.create_event()

        with self.assertRaises(NotFound):
            self.service.cancel_registration(event["id"], "Nobody")

    def test_concurrent_registration_does_not_overbook_last_seat(self) -> None:
        event = self.create_event(total_seats=1)

        def register(index: int) -> str:
            try:
                self.service.register_user(event["id"], {"user_name": f"User {index}"})
                return "registered"
            except Conflict:
                return "rejected"

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(register, range(8)))

        self.assertEqual(results.count("registered"), 1)
        self.assertEqual(results.count("rejected"), 7)
        self.assertEqual(self.service.get_event(event["id"])["total_registrations"], 1)


if __name__ == "__main__":
    unittest.main()

