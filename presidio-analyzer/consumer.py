from flask import Flask, jsonify
import redis
import json

app = Flask(__name__)

# Redis Configuration
redis_client = redis.StrictRedis(host="10.158.9.102", port=6379, db=0, decode_responses=True)

@app.route("/analyze/result/<task_id>", methods=["GET"])
def get_analyze_result(task_id):
    """
    Fetch task status and results.
    """
    # Get task status
    status = redis_client.get(f"task_status:{task_id}")
    if not status:
        return jsonify({"task_id": task_id, "status": "task not started"}), 202

    # Check if the task is still in progress
    if status == "in-progress":
        return jsonify({"task_id": task_id, "status": "task in-progress"}), 200

    # Fetch results from Redis if the task is completed
    result_key = f"task_result:{task_id}"
    result_data = redis_client.get(result_key)

    if not result_data:
        return jsonify({"task_id": task_id, "status": status, "message": "No results available"}), 200

    # Parse and return the results
    results = json.loads(result_data)
    return jsonify({"task_id": task_id, "status": status, "entities": results}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3001)
