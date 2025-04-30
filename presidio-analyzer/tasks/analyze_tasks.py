from kafka import KafkaConsumer
from presidio_analyzer.analyzer_engine import AnalyzerEngine
from presidio_analyzer import RecognizerResult
import json
import redis
import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

# Kafka Configuration
TASKS_TOPIC = "presidio-analyze-tasks"
BROKERS = ["localhost:9092"]

# Redis Configuration
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_DB = 0

# Initialize Redis
redis_client = redis.StrictRedis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB)

# Initialize Kafka Consumer
consumer = KafkaConsumer(
    TASKS_TOPIC,
    bootstrap_servers=BROKERS,
    auto_offset_reset="earliest",
    enable_auto_commit=False,  # Commit only after processing
    group_id="presidio-analyzer-group",
    value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    max_poll_records=10,  # Limit batch size
)

# Initialize Presidio Analyzer
analyzer = AnalyzerEngine()

# Logger Configuration
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("KafkaConsumer")


def serialize_results(results):
    """Convert RecognizerResult objects into JSON-serializable dictionaries."""
    return [result.to_dict() for result in results]


def process_task(task_data):
    """Process a single task."""
    try:
        task_id = task_data.get("task_id")
        text = task_data.get("text")
        language = task_data.get("language", "en")

        if text:
            logger.info(f"Processing task ID: {task_id}")
            results = analyzer.analyze(text=text, language=language)
            result_data = {"status": "completed", "result": serialize_results(results)}

            # Update the result in Redis with a TTL of 24 hours
            redis_client.setex(task_id, 86400, json.dumps(result_data))
            logger.info(f"Task ID {task_id} completed and updated in Redis.")
        else:
            error_message = {"status": "failed", "result": "No text provided"}
            redis_client.setex(task_id, 86400, json.dumps(error_message))
            logger.warning(f"Task ID {task_id} failed due to missing text.")
    except Exception as e:
        logger.error(f"Error processing task: {e}")
        if "task_id" in locals():
            error_message = {"status": "failed", "result": str(e)}
            redis_client.setex(task_id, 86400, json.dumps(error_message))
        raise e


def process_messages():
    """Consume tasks and process them in parallel."""
    logger.info("Starting to process messages from Kafka...")
    with ThreadPoolExecutor(max_workers=4) as executor:
        for message in consumer:
            task_data = message.value
            logger.info(f"Received task: {task_data}")

            # Submit task processing to the thread pool
            future = executor.submit(process_task, task_data)

            try:
                # Wait for the task to complete
                result = future.result()
                logger.info(f"Task processed: {result}")

                # Commit the Kafka offset after task completion
                consumer.commit()
            except Exception as e:
                logger.error(f"Task processing failed: {e}")


if __name__ == "__main__":
    process_messages()
