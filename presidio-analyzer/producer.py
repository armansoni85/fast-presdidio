from flask import Flask, request, jsonify
from kafka import KafkaProducer
import json
from datetime import datetime

app = Flask(__name__)

# Kafka Producer Configuration
producer = KafkaProducer(
    bootstrap_servers=['10.158.9.101:9092', '10.158.9.102:9092', '10.158.9.103:9092', '10.158.9.114:9092'],
    value_serializer=lambda v: json.dumps(v).encode('utf-8'),
    max_request_size=209715200, 
    buffer_memory=268435456,
    compression_type="gzip",
    acks='all',  # Ensure all replicas acknowledge
    retries=3,   # Retry failed sends
    retry_backoff_ms=1000  # Wait 1 second between retries 
)

@app.route('/analyze', methods=['POST'])
def analyze():
    # Parse request JSON
    data = request.get_json()
    if not data or not data.get('text'):
        return jsonify({"error": "The 'text' field is required"}), 400
 
    text = data.get('text')
    language = data.get('language', 'en')  # Default to 'en' if not provided
    entities = data.get('entities', [])  # Default to an empty list if not provided

    # Generate a unique task_id
    task_id = datetime.now().strftime("%Y%m%d%H%M%S%f")

    # Prepare message to send to Kafka
    message = {
        "task_id": task_id,
        "text": text,
        "language": language,
        "entities": entities
    }

    try:
        # Send message to Kafka topic
        producer.send('presidio-input', message)
        return jsonify({"status": "Text sent to Kafka", "task_id": task_id}), 200
    except Exception as e:
        return jsonify({"error": f"Failed to send message to Kafka: {str(e)}"}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=3000)
