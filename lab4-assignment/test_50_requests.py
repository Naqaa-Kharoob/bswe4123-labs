
import requests
import time
import statistics
import uuid
from datetime import date, timedelta


URL = "http://127.0.0.1:8000/exams"

results = []
request_ids = []

success_count = 0
failed_count = 0

start_date = date(2027, 2, 1)

for i in range(50):

    exam_id = f"EXAM{400 + i}"

    payload = {
        "exam_id": exam_id,
        "course_code": "BSWE4123",
        "day": (start_date + timedelta(days=i)).isoformat(),
        "start_hour": 10,
        "end_hour": 12,
        "students": 50
    }

    request_id = str(uuid.uuid4())

    headers = {
        "X-Request-ID": request_id
    }

    start_time = time.perf_counter()

    try:
        response = requests.post(
            URL,
            json=payload,
            headers=headers,
            timeout=30
        )

        duration = (
            time.perf_counter() - start_time
        ) * 1000

        results.append(duration)
        request_ids.append(request_id)

        if response.status_code == 201:
            success_count += 1
        else:
            failed_count += 1

        print(
            f"{exam_id}: "
            f"Status={response.status_code}, "
            f"Time={duration:.2f} ms, "
            f"Request ID={request_id}"
        )

    except requests.RequestException as exc:
        failed_count += 1
        print(f"{exam_id}: Request failed: {exc}")


if results:
    sorted_results = sorted(results)

    p50 = statistics.median(sorted_results)

    p95 = sorted_results[
        int(0.95 * (len(sorted_results) - 1))
    ]

    print("\n========== RESULTS ==========")
    print(f"Total requests: 50")
    print(f"Successful requests: {success_count}")
    print(f"Failed requests: {failed_count}")
    print(f"P50: {p50:.2f} ms")
    print(f"P95: {p95:.2f} ms")
