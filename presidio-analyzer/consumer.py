import json
import logging
import os
from datetime import datetime
from dotenv import load_dotenv
from flask import Flask, jsonify
import mysql.connector
from mysql.connector import Error

load_dotenv()

app = Flask(__name__)

# ================= LOGGING =================
log_dir = '/var/www/presidio_celery/presidio-analyzer/logs'
os.makedirs(log_dir, exist_ok=True)

logging.basicConfig(
    filename=os.path.join(log_dir, 'consumer.log'),
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s'
)

# ================= DB CONFIG (No Pooling) =================
DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME"),
    "autocommit": True
}

def get_db_connection():
    """Returns a direct connection to MySQL without using a pool."""
    return mysql.connector.connect(**DB_CONFIG)

# ================= CLEANUP LOGIC =================
def cleanup_old_tasks():
    """Deletes tasks older than 7 days to keep the DB size manageable."""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM presidio_tasks
            WHERE created_at < DATE_SUB(NOW(), INTERVAL 7 DAY)
              AND status IN ('completed', 'failed')
        """)
        logging.info(f"Cleanup finished. Rows deleted: {cursor.rowcount}")
    except Error as e:
        logging.error(f"Cleanup background task failed: {e}")
    finally:
        if conn: conn.close()

# ================= RESULT API =================
@app.route("/analyze/result/<task_id>", methods=["GET"])
def get_result(task_id):
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute("""
            SELECT task_id, status, entities, result, error_message
            FROM presidio_tasks
            WHERE task_id = %s
        """, (task_id,))

        row = cur.fetchone()

        if not row:
            return jsonify({"status": "not_found", "message": f"Task {task_id} not found"}), 404

        # Prepare base response
        response = {
            "task_id": row["task_id"],
            "status": row["status"]
        }

        # Safely parse the 'result' column (which contains the findings)
        findings = []
        if row["result"]:
            try:
                # result is stored as a JSON string in MySQL
                findings = json.loads(row["result"]) if isinstance(row["result"], str) else row["result"]
            except Exception as e:
                logging.error(f"JSON Parse error for task {task_id}: {e}")
                findings = []

        response["entities"] = findings

        #if row["status"] == "failed":
        #    response["error"] = row["error_message"]

        return jsonify(response), 200

    except Error as e:
        logging.error(f"Database error during result fetch: {e}")
        return jsonify({"status": "error", "message": "Internal Database Error"}), 500
    finally:
        if cur: cur.close()
        if conn: conn.close()

# ================= STATS API =================
@app.route("/analyze/stats", methods=["GET"])
def get_stats():
    conn = None
    cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)

        # Get counts grouped by status
        cur.execute("SELECT status, COUNT(*) AS count FROM presidio_tasks GROUP BY status")
        by_status = cur.fetchall()

        # Get total count
        cur.execute("SELECT COUNT(*) AS total FROM presidio_tasks")
        total = cur.fetchone()["total"]

        return jsonify({
            "total_tasks": total,
            "by_status": by_status,
            "timestamp": datetime.utcnow().isoformat()
        }), 200

    except Error as e:
        logging.error(f"Stats fetch failed: {e}")
        return jsonify({"error": "Database error"}), 500
    finally:
        if cur: cur.close()
        if conn: conn.close()

# ================= HEALTH CHECK =================
@app.route("/health", methods=["GET"])
def health():
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1")
        return jsonify({"status": "healthy", "vm": socket.gethostname() if 'socket' in globals() else "unknown"}), 200
    except Exception:
        return jsonify({"status": "unhealthy"}), 503
    finally:
        if conn: conn.close()

# ================= MAIN =================
if __name__ == "__main__":
    # Perform a cleanup on startup
    cleanup_old_tasks()
    # port 3001 as per your original code
    app.run(host="0.0.0.0", port=3001, threaded=True)
