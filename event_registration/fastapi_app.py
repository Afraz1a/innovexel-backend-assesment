from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal


from fastapi import FastAPI, Path, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .errors import ApiError
from .service import EventService
from .store import Database


class CreateEventRequest(BaseModel):
    name: str = Field(..., min_length=1)
    total_seats: int = Field(..., gt=0)
    event_date: str


class CreateEventResponse(BaseModel):
    id: int
    name: str
    total_seats: int
    event_date: str
    created_at: str
    total_registrations: int
    available_seats: int


class RegisterRequest(BaseModel):
    user_name: str = Field(..., min_length=1)


class RegisterResponse(BaseModel):
    id: int
    event_id: int
    user_name: str
    status: Literal["active"]
    registered_at: str


class RegistrationListResponse(BaseModel):
    registrations: list[dict[str, Any]]


class CancelResponse(BaseModel):
    id: int
    event_id: int
    user_name: str
    status: Literal["cancelled"]
    registered_at: str
    cancelled_at: str


def _get_service(database_path: str) -> EventService:
    db = Database(database_path)
    return EventService(db)


def create_app(database_path: str, *, title: str = "Event Registration API") -> FastAPI:
    service = _get_service(database_path)
    app = FastAPI(title=title)

    @app.exception_handler(ApiError)
    async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/events", response_model=CreateEventResponse, status_code=201)
    async def create_event(body: CreateEventRequest) -> CreateEventResponse:
        created = service.create_event(body.model_dump())
        return CreateEventResponse(**created)

    @app.get("/events")
    async def list_events(
        upcoming_only: bool = Query(False, description="When true, only return upcoming events"),
        sort: Literal["id", "date"] | None = Query(None, description="Sort by id or date"),
    ) -> dict[str, Any]:
        events = service.list_events(upcoming_only=upcoming_only, sort_by=sort)
        return {"events": events}

    @app.get("/events/{event_id}")
    async def get_event(
        event_id: int = Path(..., gt=0, description="Positive integer event id"),
    ) -> dict[str, Any]:
        return service.get_event(event_id)

    @app.post(
        "/events/{event_id}/registrations",
        response_model=RegisterResponse,
        status_code=201,
    )
    async def register_user(
        body: RegisterRequest,
        event_id: int = Path(..., gt=0),
    ) -> RegisterResponse:
        registration = service.register_user(event_id, body.model_dump())
        return RegisterResponse(**registration)

    @app.get("/events/{event_id}/registrations", response_model=RegistrationListResponse)
    async def list_registrations(
        event_id: int = Path(..., gt=0),
    ) -> RegistrationListResponse:
        regs = service.list_active_registrations(event_id)
        return RegistrationListResponse(registrations=regs)

    @app.delete("/events/{event_id}/registrations/{user_name}", response_model=CancelResponse)
    async def cancel_registration(
        user_name: str,
        event_id: int = Path(..., gt=0),
    ) -> CancelResponse:

        cancellation = service.cancel_registration(event_id, user_name)
        return CancelResponse(**cancellation)

    return app

