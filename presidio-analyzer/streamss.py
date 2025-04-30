from presidio_analyzer import AnalyzerEngine
from kafka import KafkaConsumer, KafkaProducer
import json
import logging
import redis
from multiprocessing import Pool, cpu_count
import time
from presidio_analyzer.nlp_engine.spacy_nlp_engine import SpacyNlpEngine
from tenacity import retry, stop_after_attempt, wait_fixed

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

# Initialize Presidio Analyzer
analyzer = AnalyzerEngine()

# Increase the max_length for Spacy's NLP pipeline to handle large texts
if isinstance(analyzer.nlp_engine.nlp, SpacyNlpEngine):
    analyzer.nlp_engine.nlp.max_length = 10000000  # 10 MB limit

# Redis Configuration (Replace with your Redis VM IP)
redis_pool = redis.ConnectionPool(
    host="10.158.9.102",  # Redis VM IP
    port=6379,
    db=0,
    decode_responses=True,
    socket_timeout=10,
    socket_connect_timeout=10
)
redis_client = redis.StrictRedis(connection_pool=redis_pool)

# Kafka Cluster Configuration (All 4 VMs)
kafka_brokers = [
    "10.158.9.101:9092",
    "10.158.9.102:9092",
    "10.158.9.103:9092",
    "10.158.9.114:9092"
]

# Kafka Consumer (reads from presidio-input)
consumer = KafkaConsumer(
    'presidio-input',
    bootstrap_servers=kafka_brokers,
    group_id='test-consumer-group',
    value_deserializer=lambda v: json.loads(v.decode('utf-8')),
    session_timeout_ms=300000,
    max_poll_interval_ms=900000,
    max_partition_fetch_bytes=209715200,  # 200 MB
    enable_auto_commit=False,  # Manual offset commits
    auto_offset_reset="earliest"
)

# Kafka Producer (writes to presidio-output and DLQ)
producer = KafkaProducer(
    bootstrap_servers=kafka_brokers,
    value_serializer=lambda v: json.dumps(v).encode('utf-8'),
    max_request_size=209715200,  # 200 MB
    acks='all',  # Ensure message durability
    retries=3  # Retry failed sends
)

def chunk_text(text, chunk_size=1000000):  # 1 MB chunks
    """Splits text into chunks of specified size."""
    return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]

def update_task_status(task_id, status):
    """Update the status of a task in Redis with retries."""
    try:
        redis_client.set(f"task_status:{task_id}", status)
    except redis.RedisError as e:
        logging.error(f"Redis error updating status: {e}")
        raise

@retry(stop=stop_after_attempt(3), wait=wait_fixed(2))
def process_chunk(args):
    """Process a single chunk of text using Presidio Analyzer."""
    task_id, chunk, entities, language, start_offset = args
    try:
        chunk_results = analyzer.analyze(
            text=chunk,
            entities=entities,
            language=language
        )
        adjusted_results = []
        for result in chunk_results:
            adjusted_result = result.to_dict()
            adjusted_result['start'] += start_offset
            adjusted_result['end'] += start_offset
            adjusted_results.append(adjusted_result)
        return adjusted_results
    except Exception as e:
        logging.error(f"Error processing chunk: {e}")
        raise

def process_message(message):
    """Process a single Kafka message."""
    start_time = time.time()
    text = message.get('text', '')
    task_id = message.get('task_id', '')
    language = message.get("language", "en")
    entities = message.get('entities', [])

    if not text:
        logging.warning("Received message with no text field.")
        update_task_status(task_id, "failed")
        return

    try:
        # Update status to "in-progress"
        update_task_status(task_id, "in-progress")

        # Split text into 1 MB chunks
        chunks = chunk_text(text)
        combined_results = []
        start_offset = 0

        with Pool(processes=cpu_count()) as pool:  # Use all available cores
            args = [(task_id, chunk, entities, language, start_offset + i * len(chunk)) 
                    for i, chunk in enumerate(chunks)]
            results = pool.map(process_chunk, args)
            for res in results:
                combined_results.extend(res)

        # Save results to Redis
        redis_client.set(f"task_result:{task_id}", json.dumps(combined_results))
        update_task_status(task_id, "completed")
        logging.info(f"Task {task_id} completed in {time.time() - start_time:.2f}s")

    except Exception as e:
        logging.error(f"Failed to process task {task_id}: {e}")
        update_task_status(task_id, "failed")
        producer.send('presidio-dlq', value=message)
        producer.flush()

def main():
    """Main processing loop."""
    logging.info("Kafka consumer started.")
    for msg in consumer:
        try:
            process_message(msg.value)
            consumer.commit()
        except Exception as e:
            logging.error(f"Fatal error: {e}")
            producer.send('presidio-dlq', value=msg.value)
            producer.flush()

if __name__ == "__main__":
    main()
