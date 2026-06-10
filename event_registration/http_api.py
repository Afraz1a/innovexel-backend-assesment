from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .errors import ApiError, BadRequest, NotFound
from .service import EventService
from .store import Database


def parse_event_id(value: str) -> int:
    try:
        event_id = int(value)
    except ValueError as exc:
        raise BadRequest("invalid_event_id", "Event ID must be an integer.") from exc

    if event_id <= 0:
        raise BadRequest("invalid_event_id", "Event ID must be a positive integer.")
    return event_id


class EventRequestHandler(BaseHTTPRequestHandler):
    service: EventService

    def do_GET(self) -> None:
        self._handle_request()

    def do_POST(self) -> None:
        self._handle_request()

    def do_DELETE(self) -> None:
        self._handle_request()

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"{self.address_string()} - {fmt % args}")

    def _handle_request(self) -> None:
        try:
            parsed = urlparse(self.path)
            parts = [part for part in parsed.path.strip("/").split("/") if part]
            query = parse_qs(parsed.query)

            if self.command == "GET" and parts == ["health"]:
                self._send_json(200, {"status": "ok"})
                return

            if self.command == "POST" and parts == ["events"]:
                event = self.service.create_event(self._read_json_body())
                self._send_json(201, event)
                return

            if self.command == "GET" and parts == ["events"]:
                upcoming_only = query.get("upcoming_only", ["false"])[0].lower() in {"1", "true", "yes"}
                sort = query.get("sort", [None])[0]
                self._send_json(200, {"events": self.service.list_events(upcoming_only, sort)})
                return

            if len(parts) == 2 and parts[0] == "events" and self.command == "GET":
                self._send_json(200, self.service.get_event(parse_event_id(parts[1])))
                return

            if len(parts) == 3 and parts[0] == "events" and parts[2] == "registrations":
                event_id = parse_event_id(parts[1])
                if self.command == "POST":
                    registration = self.service.register_user(event_id, self._read_json_body())
                    self._send_json(201, registration)
                    return
                if self.command == "GET":
                    registrations = self.service.list_active_registrations(event_id)
                    self._send_json(200, {"registrations": registrations})
                    return

            if (
                len(parts) == 4
                and parts[0] == "events"
                and parts[2] == "registrations"
                and self.command == "DELETE"
            ):
                event_id = parse_event_id(parts[1])
                user_name = unquote(parts[3])
                cancellation = self.service.cancel_registration(event_id, user_name)
                self._send_json(200, cancellation)
                return

            raise NotFound("route_not_found", "Route not found.")
        except ApiError as error:
            self._send_json(error.status_code, {"error": {"code": error.code, "message": error.message}})
        except json.JSONDecodeError:
            self._send_json(400, {"error": {"code": "invalid_json", "message": "Request body must be valid JSON."}})
        except Exception as exc:
            self._send_json(
                500,
                {"error": {"code": "internal_server_error", "message": "An unexpected error occurred."}},
            )
            print(f"Unhandled error: {exc!r}")

    def _read_json_body(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8") if length else "{}"
        payload = json.loads(raw_body)
        if not isinstance(payload, dict):
            raise BadRequest("invalid_json_body", "Request body must be a JSON object.")
        return payload

    def _send_json(self, status_code: int, payload: dict[str, object]) -> None:
        encoded = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def create_server(host: str, port: int, database_path: str | Path) -> ThreadingHTTPServer:
    database = Database(database_path)
    service = EventService(database)

    class Handler(EventRequestHandler):
        pass

    Handler.service = service
    return ThreadingHTTPServer((host, port), Handler)

