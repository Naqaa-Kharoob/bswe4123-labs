
import os
import re
import asyncio
import httpx

from datetime import date

from fastapi import FastAPI, HTTPException, Request
from pydantic import (
    BaseModel,
    Field,
    field_validator,
    model_validator,
    ValidationError
)
from pydantic_core import PydanticCustomError

from observability import configure_observability, log_event


app = FastAPI(title="Exam Scheduler Service")

logger = configure_observability(app, "exam_scheduler_service")



ROOM_BOOKING_URL = os.getenv(
    "ROOM_BOOKING_URL",
    "http://127.0.0.1:8001"
)

ROOM_BOOKING_TIMEOUT = float(
    os.getenv("ROOM_BOOKING_TIMEOUT", "2")
)

ROOM_BOOKING_MAX_RETRIES = int(
    os.getenv("ROOM_BOOKING_MAX_RETRIES", "3")
)



class Exam(BaseModel):
    exam_id: str
    course_code: str
    day: date
    start_hour: int = Field(ge=8, le=20)
    end_hour: int = Field(ge=8, le=20)
    students: int

    @field_validator("exam_id")
    @classmethod
    def validate_exam_id(cls, value):
        if not re.fullmatch(r"EXAM\d+", value):
            raise ValueError(
                "Exam ID must start with EXAM followed by numbers"
            )
        return value

    @field_validator("course_code")
    @classmethod
    def validate_course_code(cls, value):
        if not re.fullmatch(r"BSWE\d{4}", value):
            raise ValueError(
                "Course code must start with BSWE followed by 4 digits"
            )
        return value

    @field_validator("students")
    @classmethod
    def validate_students(cls, value):
        if not 1 <= value <= 500:
            raise ValueError(
                "Number of students must be between 1 and 500"
            )
        return value

    @field_validator("day")
    @classmethod
    def validate_day(cls, value):
        if value < date.today():
            raise ValueError(
                "Exam date cannot be in the past"
            )
        return value

    @model_validator(mode="wrap")
    @classmethod
    def validate_exam_time(cls, values, handler):
        errors = []

        try:
            exam = handler(values)

            if exam.end_hour <= exam.start_hour:
                raise ValueError(
                    "End hour must be after start hour"
                )

            return exam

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



@app.get("/config")
def get_config():
    return {
        "room_booking_url": ROOM_BOOKING_URL,
        "timeout": ROOM_BOOKING_TIMEOUT,
        "max_retries": ROOM_BOOKING_MAX_RETRIES
    }



def log_retry(request_id, attempt, reason):
    log_event(logger, {
        "event": "retry",
        "service": "exam_scheduler_service",
        "request_id": request_id,
        "attempt": attempt,
        "reason": reason
    })



async def call_room_booking(
    method,
    path,
    request_id,
    json_data=None
):
    headers = {
        "X-Request-ID": request_id
    }

    async with httpx.AsyncClient(
        timeout=ROOM_BOOKING_TIMEOUT,
        trust_env=False
    ) as client:

        for attempt in range(ROOM_BOOKING_MAX_RETRIES + 1):

            try:
                response = await client.request(
                    method,
                    f"{ROOM_BOOKING_URL}{path}",
                    json=json_data,
                    headers=headers
                )

                
                if response.status_code == 409:
                    return response

                
                if response.status_code >= 500:

                    reason = (
                        f"Room Booking Service returned "
                        f"status {response.status_code}"
                    )

                    if attempt < ROOM_BOOKING_MAX_RETRIES:
                        log_retry(
                            request_id,
                            attempt + 1,
                            reason
                        )

                        await asyncio.sleep(
                            0.5 * (2 ** attempt)
                        )
                        continue

                    raise HTTPException(
                        status_code=502,
                        detail=(
                            "Room Booking Service returned "
                            "an error after all retries"
                        )
                    )

                return response

            
            except (
                httpx.ConnectError,
                httpx.ConnectTimeout
            ) as exc:

                if attempt < ROOM_BOOKING_MAX_RETRIES:
                    log_retry(
                        request_id,
                        attempt + 1,
                        f"Connection failed: {str(exc)}"
                    )

                    await asyncio.sleep(
                        0.5 * (2 ** attempt)
                    )
                    continue

                raise HTTPException(
                    status_code=503,
                    detail="Cannot reach Room Booking Service"
                )

            
            except httpx.TimeoutException:

                if attempt < ROOM_BOOKING_MAX_RETRIES:
                    log_retry(
                        request_id,
                        attempt + 1,
                        "Request timed out"
                    )

                    await asyncio.sleep(
                        0.5 * (2 ** attempt)
                    )
                    continue

                raise HTTPException(
                    status_code=504,
                    detail="Room Booking Service request timed out"
                )



@app.post("/exams", status_code=201)
async def create_exam(exam: Exam, request: Request):

    request_id = request.state.request_id

    
    response = await call_room_booking(
        "GET",
        "/rooms",
        request_id
    )

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve rooms from Room Booking Service"
        )

    rooms = response.json()

    
    suitable_rooms = [
        room for room in rooms
        if room["capacity"] >= exam.students
    ]

    suitable_rooms.sort(
        key=lambda room: room["capacity"]
    )

    
    for room in suitable_rooms:

        booking_data = {
            "course_code": exam.course_code,
            "room_id": room["id"],
            "booking_date": exam.day.isoformat(),
            "start_hour": exam.start_hour,
            "end_hour": exam.end_hour,
            "students": exam.students,
            "purpose": f"Exam {exam.course_code}"
        }

        booking_response = await call_room_booking(
            "PUT",
            f"/bookings/{exam.exam_id}",
            request_id,
            booking_data
        )

       
        if booking_response.status_code in [200, 201]:
            return {
                "message": "Exam room booked successfully",
                "exam_id": exam.exam_id,
                "course_code": exam.course_code,
                "room": room,
                "request_id": request_id
            }

       
        if booking_response.status_code == 409:
            continue

        raise HTTPException(
            status_code=502,
            detail="Unexpected response from Room Booking Service"
        )

   
    raise HTTPException(
        status_code=409,
        detail="No free room large enough for this exam"
    )
