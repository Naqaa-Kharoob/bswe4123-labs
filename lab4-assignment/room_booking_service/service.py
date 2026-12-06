
import asyncio
import os
import re
import random
from datetime import date

from fastapi import FastAPI, HTTPException, Request, Response, Path
from pydantic import (
    BaseModel,
    Field,
    field_validator,
    model_validator,
    ValidationError
)
from pydantic_core import PydanticCustomError

from observability import configure_observability, log_event


app = FastAPI(title="Campus Room Booking Service")

logger = configure_observability(app, "room_booking_service")

DELAY = float(os.getenv("ROOM_BOOKING_DELAY", "0"))
FAILURE_RATE = float(os.getenv("FAILURE_RATE", "0"))


@app.middleware("http")
async def slow_down(request: Request, call_next):
    if DELAY > 0:
        await asyncio.sleep(DELAY)

    return await call_next(request)


class Room(BaseModel):
    id: str = Field(min_length=1)
    building: str = Field(min_length=1)
    capacity: int = Field(ge=1)


class Booking(BaseModel):
    course_code: str
    room_id: str
    booking_date: date
    start_hour: int = Field(ge=8, le=20)
    end_hour: int = Field(ge=8, le=20)
    students: int = Field(ge=1, le=500)
    purpose: str = Field(min_length=3)

    @field_validator("course_code")
    @classmethod
    def validate_course_code(cls, value):
        if not re.fullmatch(r"BSWE\d{4}", value):
            raise ValueError(
                "Course code must start with BSWE followed by 4 digits"
            )
        return value

    @field_validator("booking_date")
    @classmethod
    def validate_booking_date(cls, value):
        if value < date.today():
            raise ValueError("Exam date cannot be in the past")
        return value

    @model_validator(mode="wrap")
    @classmethod
    def validate_exam_time(cls, values, handler):
        errors = []

        try:
            booking = handler(values)

            if booking.end_hour <= booking.start_hour:
                raise ValueError(
                    "End hour must be after start hour"
                )

            return booking

        except ValidationError as exc:
            errors.extend(exc.errors())

        if isinstance(values, dict):
            start = values.get("start_hour")
            end = values.get("end_hour")

            if (
                isinstance(start, int)
                and not isinstance(start, bool)
                and isinstance(end, int)
                and not isinstance(end, bool)
                and end <= start
            ):
                errors.append({
                    "type": PydanticCustomError(
                        "invalid_exam_time",
                        "End hour must be after start hour"
                    ),
                    "loc": ("end_hour",),
                    "input": end
                })

        raise ValidationError.from_exception_data(
            cls.__name__,
            errors
        )


rooms: dict[str, Room] = {}
bookings: dict[str, Booking] = {}


@app.post("/rooms", status_code=201)
def create_room(room: Room):
    if room.id in rooms:
        raise HTTPException(
            status_code=409,
            detail="Room already exists"
        )

    rooms[room.id] = room
    return room


@app.get("/rooms")
def get_rooms():
    return list(rooms.values())


@app.get("/rooms/{room_id}")
def get_room(room_id: str):
    if room_id not in rooms:
        raise HTTPException(
            status_code=404,
            detail="Room not found"
        )

    return rooms[room_id]


@app.put("/bookings/{booking_id}", status_code=201)
def create_booking(
    request: Request,
    booking_id: str = Path(pattern=r"^EXAM\d+$"),
    booking: Booking = None,
    response: Response = None
):
    
    if booking.room_id not in rooms:
        raise HTTPException(
            status_code=404,
            detail="Room not found"
        )

    if booking_id in bookings:
        if bookings[booking_id] == booking:
            response.status_code = 200
            return {
                "booking_id": booking_id,
                **booking.model_dump()
            }

        raise HTTPException(
            status_code=409,
            detail="Booking ID already exists with different data"
        )

    for existing in bookings.values():
        if (
            existing.room_id == booking.room_id
            and existing.booking_date == booking.booking_date
            and booking.start_hour < existing.end_hour
            and existing.start_hour < booking.end_hour
        ):
            raise HTTPException(
                status_code=409,
                detail="Room is already booked during this time"
            )

  
    if random.random() < FAILURE_RATE:
        request_id = request.state.request_id

        log_event(logger, {
            "event": "simulated_failure",
            "service": "room_booking_service",
            "request_id": request_id,
            "booking_id": booking_id,
            "reason": "Random simulated failure"
        })

        raise HTTPException(
            status_code=500,
            detail="Simulated Room Booking Service failure"
        )

 
    bookings[booking_id] = booking

    return {
        "booking_id": booking_id,
        **booking.model_dump()
    }


@app.get("/bookings/{booking_id}")
def get_booking(booking_id: str):
    if booking_id not in bookings:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    return {
        "booking_id": booking_id,
        **bookings[booking_id].model_dump()
    }


@app.delete("/bookings/{booking_id}", status_code=204)
def delete_booking(booking_id: str):
    if booking_id not in bookings:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    del bookings[booking_id]
    return Response(status_code=204)
