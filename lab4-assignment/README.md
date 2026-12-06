# Lab 4 – Distributed Software Systems

## Project Overview

In this lab, I worked on two services that communicate with each other:

1. **Exam Scheduler Service:** receives exam requests and searches for a suitable room.
2. **Room Booking Service:** manages rooms and bookings and checks if a room is available.

The Exam Scheduler sends requests to the Room Booking Service to get available rooms and book a room for each exam.

I also added validation, error handling, logging, request IDs, and retry handling to make the communication between the two services easier to follow and test.

## Project Structure

```text
lab4-assignment/
│
├── exam_scheduler_service/
│   ├── service.py
│   └── requirements.txt
│
├── room_booking_service/
│   ├── service.py
│   └── requirements.txt
│
├── observability.py
├── test_50_requests.py
└── README.md
```

## Requirements

Both services use the following Python packages:

- FastAPI
- Uvicorn
- HTTPX
- Pydantic

The testing script also uses the `requests` package.

## How to Run the Project

### 1. Install the required packages

Open a terminal in the project folder and install the packages:

```bash
pip install fastapi uvicorn httpx pydantic requests
```

### 2. Run the Room Booking Service

Open the first terminal and run:

```powershell
$env:ROOM_BOOKING_DELAY="0"
$env:FAILURE_RATE="0.3"
uvicorn room_booking_service.service:app --reload --port 8001
```

The failure rate is set to 0.3 to simulate random failures during the tests.

### 3. Run the Exam Scheduler Service

Open another terminal and run:

```powershell
$env:ROOM_BOOKING_URL="http://127.0.0.1:8001"
$env:ROOM_BOOKING_TIMEOUT="2"
$env:ROOM_BOOKING_MAX_RETRIES="3"
uvicorn exam_scheduler_service.service:app --reload --port 8000
```

The Exam Scheduler communicates with the Room Booking Service using this URL.

### 4. Create a Room

Before sending exam requests, I created a room in the Room Booking Service.

I used the following endpoint:

```text
POST http://127.0.0.1:8001/rooms
```

Example request body:

```json
{
  "id": "R103",
  "building": "A",
  "capacity": 100
}
```

I used this room for testing the exam requests.

**Note:** The rooms and bookings are stored in memory, so they are cleared when the Room Booking Service restarts. A room must be created again after restarting the service.

## Task 1 – Input Validation

I added validation to both services to make sure that the received data is correct before processing it.

The validations include:

- Course codes must start with `BSWE` followed by four digits.
- Exam IDs must start with `EXAM` followed by numbers.
- The end hour must be greater than the start hour.
- The number of students must be between 1 and 500.
- The exam date cannot be in the past.
- The start and end hours must be within the allowed range.

I also handled validation errors so that if more than one field is invalid, the response includes all the validation errors together with status code `422`.

## Task 2 – Logging and Request ID

I created a shared file called `observability.py` to handle logging and error responses for both services.

For each request, the system generates a unique Request ID if one is not already provided.

The Request ID is used to follow the same request between the two services.

The Exam Scheduler sends the same Request ID to the Room Booking Service in every call, including retry attempts.

I also added logging information such as:

- Service name
- Request ID
- HTTP method and path
- Response status code
- Request duration
- Retry attempt and failure reason

This makes it easier to understand what happened during a request and where a failure occurred.

## Task 3 – HTTP Status Codes

I tested the following situations to check how the Exam Scheduler handles different responses:

| Situation | Status Code | Next Action |
|---|---:|---|
| Exam is successfully booked | 201 | Return the booking details to the client. |
| No suitable room is available | 409 | Return an error because no room is free. |
| Invalid input data | 422 | Return the validation errors and correct the input. |
| Room Booking returns server errors after all retries | 502 | Return an error because the service failed after retrying. |
| Room Booking Service cannot be reached | 503 | Check the service connection and try again later. |
| Room Booking Service takes too long to respond | 504 | Return a timeout error. |

I tested these cases by changing the service configuration and sending different requests.

## Task 4 – Testing 50 Requests

I created a Python script called `test_50_requests.py` to send 50 exam requests to the Exam Scheduler Service.

For each request, the script generates a unique Exam ID and Request ID, sends the request, and measures its response time.

The Room Booking Service was configured with a failure rate of 0.3 to simulate random failures and test the retry mechanism.

### Test Results

After running the script, I got the following results:

| Measurement | Result |
|---|---:|
| Total requests | 50 |
| Successful requests | 49 |
| Failed requests | 1 |
| Requests that succeeded after retries | 18 |
| P50 response time | 147.61 ms |
| P95 response time | 1681.65 ms |

The results show that most requests were completed successfully. Some requests needed more than one attempt because of the simulated failures.

One request failed with status code `502` because the Room Booking Service continued returning errors until all retry attempts were used.

The P95 response time was higher than the P50 because requests that needed retries took more time to complete.

### How to Run the Test

After starting both services and creating a room, run:

```bash
python test_50_requests.py
```

The script prints the status code and response time for each request, then displays the final results.

## Cross-Service Request Trace

I selected one request that failed several times before succeeding, and followed it using its Request ID.

**Request Information:**

- Exam ID: `EXAM403`
- Request ID: `a162038c-0fdd-490a-ab85-b0393449f8c5`
- Final HTTP Status: `201 Created`
- Total Duration: `3646.88 ms`

### Request Execution

1. The Exam Scheduler received the exam request.
2. It sent a `GET /rooms` request to the Room Booking Service, and received `200 OK`.
3. The first attempt to book the room returned `500`.
4. The second attempt also returned `500`.
5. The third attempt returned `500`.
6. The fourth attempt succeeded and returned `201 Created`.
7. Finally, the Exam Scheduler returned `201 Created` to the client.

The same Request ID was used in both services and across all retry attempts.

This helped me follow the request from the Exam Scheduler to the Room Booking Service and understand what happened during each attempt.

## Conclusion

In this lab, I learned how two independent services communicate with each other and how to handle failures during this communication.

I also practiced input validation, logging, request tracking, retry handling, and measuring response times.

The testing results helped me understand how simulated failures affect the system and how retries can help requests succeed without sending a new request from the client.