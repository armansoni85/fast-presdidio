import zlib
import json
import logging
import os
import hashlib
import time
from datetime import datetime
import uuid
from flask import Flask, request, jsonify
from kafka import KafkaProducer
import redis
import mysql.connector
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)

# ================= LOGGING =================
log_dir = '/var/www/presidio_celery/presidio-analyzer/logs'
os.makedirs(log_dir, exist_ok=True)

logging.basicConfig(
    filename=os.path.join(log_dir, 'producer.log'),
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)

# ================= REDIS CONFIG =================
REDIS_HOST = "10.158.9.101"
REDIS_PORT = 6379
REDIS_MAX_GB = 18  # must match redis.conf maxmemory

redis_client = redis.StrictRedis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    decode_responses=False,
    socket_timeout=60,
    socket_connect_timeout=10
)

# ================= DB CONFIG =================
DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME"),
}

# ================= KAFKA CONFIG =================
producer = KafkaProducer(
    bootstrap_servers=[
        "10.158.9.102:9092",
        "10.158.9.103:9092"
    ],
    value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    compression_type="gzip",
    max_request_size=5242880,
    acks="all",
    retries=3
)

# ================= DB HELPER =================
def create_initial_task(task_id, size_mb, language):
    conn = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO presidio_tasks
            (task_id, status, text_length, language, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (task_id, "queued", size_mb, language)
        )
        conn.commit()
    except Exception as e:
        logging.error(f"DB insert failed for {task_id}: {e}")
        raise
    finally:
        if conn:
            conn.close()

# ================= API =================
@app.route("/analyze", methods=["POST"])
def analyze():

    # ---------- 1. REDIS MEMORY BACKPRESSURE ----------
    try:
        info = redis_client.info("memory")
        used_gb = info["used_memory"] / (1024 ** 3)

        if used_gb >= REDIS_MAX_GB * 0.95:
            return jsonify({
                "error": "Too many requests",
                "message": "System at capacity. Please retry later."
            }), 429

    except Exception as e:
        logging.error(f"Redis health check failed: {e}")
        return jsonify({
            "error": "Service unavailable",
            "message": "Redis health check failed"
        }), 503

    # ---------- 2. INPUT VALIDATION ----------
    data = request.get_json(silent=True)
    if not data or "text" not in data:
        return jsonify({"error": "text field required"}), 400

    text = data["text"]
    language = data.get("language", "en")
    entities = data.get("entities", [])

    size_mb = round(len(text) / (1024 * 1024), 2)

    task_id = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}"

    redis_key = f"payload:{task_id}"

    try:
        # ---------- 3. DB ROW ----------
        create_initial_task(task_id, size_mb, language)

        # ---------- 4. COMPRESS ----------
        compressed_data = zlib.compress(text.encode("utf-8"))

        # ---------- 5. REDIS WRITE ----------
        redis_client.set(redis_key, compressed_data, ex=18000)

        # ---------- 5.1 REDIS VISIBILITY BARRIER (CRITICAL) ----------
        for attempt in range(5):
            if redis_client.exists(redis_key):
                break
            time.sleep(0.05)
        else:
            raise RuntimeError(f"Redis write not visible for key {redis_key}")

        # ---------- 6. KAFKA SEND (ONLY AFTER REDIS CONFIRMED) ----------
        message = {
            "task_id": task_id,
            "redis_key": redis_key,
            "language": language,
            "entities": entities,
            "size_mb": size_mb
        }

        future = producer.send("presidio-input", message)
        future.get(timeout=10)

        logging.info(f"Task queued successfully: {task_id}")

        return jsonify({
            "status": "queued",
            "task_id": task_id
        }), 200

    except redis.exceptions.ResponseError as e:
        if "OOM" in str(e):
            logging.warning(f"Redis OOM for task {task_id}")
            return jsonify({
                "error": "Too many requests",
                "message": "Redis memory full. Try again later."
            }), 429
        logging.error(f"Redis error for {task_id}: {e}")
        return jsonify({"error": "Internal server error"}), 500

    except Exception as e:
        logging.error(f"Producer error for {task_id}: {e}")
        return jsonify({"error": "Internal server error"}), 500


# ================= RUN =================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3000, threaded=True)
