import requests
import time
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

PRESIDIO_ANALYZE_URL = "http://localhost:3000/analyze"
PRESIDIO_RESULT_URL_TEMPLATE = "http://10.158.9.101:3001/analyze/result/{}"

ENTITY_TYPES = ["HIPAAREG", "HIPAA_HITECH_LOW_THRESHOLD", "HIPAA_HITECH_MEDIUM"]
LOG_FILE = "logs.txt"

LONG_TEXT = (
    "Patient Identification Number: 123456 was admitted on DOB 12/04/1982. "
    "His SSN is 123-45-6789. The doctor, John Smith, diagnosed him with Typhoid meningitis, "
    "an ICD-10 classified condition (A0101). He was prescribed ABACAVIR SULFATE and 8-HOUR BAYER "
    "for treatment. The NPI of the referring doctor is 1234567893. Another patient, PIN 654321, "
    "was treated on Date of Service 04-05-2023 for Cholera due to Vibrio cholerae 01. "
) * 3

# Global list to store all request total latencies
latencies = []

def log(msg):
    print(msg)
    with open(LOG_FILE, "a") as f:
        f.write(msg + "\n")

def send_request(entity_type, idx):
    payload = {"text": LONG_TEXT, "entities": [entity_type]}
    log(f"\n🚀 Request {idx} to {entity_type}:\n{json.dumps(payload, indent=2)}")
    try:
        total_start = time.time()

        # Send POST request
        post_start = time.time()
        response = requests.post(PRESIDIO_ANALYZE_URL, json=payload)
        post_duration = time.time() - post_start
        resp_json = response.json()
        log(f"✅ [Req {idx}] Response in {post_duration:.2f}s:\n{json.dumps(resp_json, indent=2)}")

        # Extract task_id
        task_id = resp_json.get("task_id")
        if not task_id:
            log(f"⚠️ No task_id returned for request {idx}")
            return

        # Wait and send GET request for result
        time.sleep(1)
        get_start = time.time()
        result_response = requests.get(PRESIDIO_RESULT_URL_TEMPLATE.format(task_id))
        get_duration = time.time() - get_start
        result_json = result_response.json()
        log(f"📥 [Req {idx}] Result in {get_duration:.2f}s:\n{json.dumps(result_json, indent=2)}")

        # Total round-trip latency
        total_latency = time.time() - total_start
        latencies.append(total_latency)
        log(f"⏱️ [Req {idx}] Total round-trip latency: {total_latency:.2f}s")

    except Exception as e:
        log(f"❌ Request {idx} failed: {e}")

# Init log file
with open(LOG_FILE, "w") as f:
    f.write(f"Log started at {datetime.now()}\n\n")

# Configuration
TOTAL_REQUESTS = 50
BATCH_SIZE = 10
DELAY_SECONDS = 10

# Start batch processing
overall_start = time.time()
with ThreadPoolExecutor(max_workers=BATCH_SIZE) as executor:
    futures = []
    for batch_start in range(0, TOTAL_REQUESTS, BATCH_SIZE):
        log(f"\n🔄 Starting batch {batch_start // BATCH_SIZE + 1}...\n")
        for i in range(BATCH_SIZE):
            req_id = batch_start + i + 1
            entity = ENTITY_TYPES[req_id % len(ENTITY_TYPES)]
            futures.append(executor.submit(send_request, entity, req_id))
        time.sleep(DELAY_SECONDS)

    for future in as_completed(futures):
        pass

overall_end = time.time()
total_duration = overall_end - overall_start

# Summary
if latencies:
    min_latency = min(latencies)
    max_latency = max(latencies)
    avg_latency = sum(latencies) / len(latencies)
else:
    min_latency = max_latency = avg_latency = 0

log(f"\n📊 Total messages processed: {len(latencies)}")
log(f"📈 Summary of total_latency_seconds:")
log(f"   Min: {min_latency:.2f}s")
log(f"   Max: {max_latency:.2f}s")
log(f"   Avg: {avg_latency:.2f}s")
log(f"\n⏱️ Total execution time for {TOTAL_REQUESTS} requests: {total_duration:.2f}s")
