from concurrent.futures import ThreadPoolExecutor
import json
import logging
import os
from datetime import datetime
from flask import Flask, request, jsonify
from kafka import KafkaProducer, KafkaConsumer
from kafka.errors import KafkaError
from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.recognizer_registry import RecognizerRegistry
import threading

# Environment Configurations
KAFKA_BROKER = os.environ.get("KAFKA_BROKER", "10.158.9.102:9092")
INPUT_TOPIC = "presidio-input"
OUTPUT_TOPIC = "presidio-output"
CONSUMER_GROUP = "test-consumer-group"

CHUNK_SIZE = 4000  # Define chunk size for long text processing
DEFAULT_PORT = "3000"

# Logging Configuration
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("presidio-analyzer")

class Server:
    def __init__(self):
        logger.info("Starting Presidio Analyzer Server")

        self.registry = RecognizerRegistry()
        self.engine = AnalyzerEngine(registry=self.registry)
        self.executor = ThreadPoolExecutor(max_workers=os.cpu_count() * 2)

        # Kafka Producer and Consumer
        self.kafka_producer = self._create_kafka_producer()
        self.kafka_consumer = self._create_kafka_consumer()

        # Load Recognizers
        self._load_recognizers()

        # Flask App Initialization
        self.app = Flask(__name__)
        self.add_routes()

        # Start Kafka Consumer in Background
        self.running = True
        threading.Thread(target=self.start_kafka_consumer, daemon=True).start()

    def _create_kafka_producer(self):
        try:
            producer = KafkaProducer(
                bootstrap_servers=KAFKA_BROKER,
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                linger_ms=50,
                retries=5
            )
            logger.info("Kafka producer created successfully.")
            return producer
        except KafkaError as e:
            logger.error(f"Failed to create Kafka producer: {e}")
            raise

    def _create_kafka_consumer(self):
        try:
            consumer = KafkaConsumer(
                INPUT_TOPIC,
                bootstrap_servers=[KAFKA_BROKER],
                group_id=CONSUMER_GROUP,
                value_deserializer=lambda v: json.loads(v.decode("utf-8")),
                auto_offset_reset="earliest"
            )
            logger.info("Kafka consumer created successfully.")
            return consumer
        except KafkaError as e:
            logger.error(f"Failed to create Kafka consumer: {e}")
            raise

    def _load_recognizers(self):
        try:
            self.registry.load_predefined_recognizers()
            logger.info("All predefined recognizers loaded successfully.")
        except Exception as e:
            logger.error(f"Failed to load recognizers: {e}")
            raise

    def chunk_text(self, text, chunk_size=CHUNK_SIZE):
        """
        Split long text into chunks of a specified size.
        """
        chunks = [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]
        logger.info(f"Text split into {len(chunks)} chunks.")
        return chunks

    def process_chunk(self, chunk, entities):
        """
        Process a single chunk of text using Presidio Analyzer.
        """
        try:
            logger.info(f"Analyzing chunk: {chunk[:50]}...")  # Log the start of the chunk
            results = self.engine.analyze(
                text=chunk,
                entities=entities or [],  # Default to an empty list if entities are None
                language="en"
            )
            return {
                "original_text": chunk,
                "entities": [result.to_dict() for result in results]
            }
        except Exception as e:
            logger.error(f"Error analyzing chunk: {e}")
            return {"error": str(e)}

    def start_kafka_consumer(self):
        logger.info("Starting Kafka consumer thread.")
        for message in self.kafka_consumer:
            try:
                task = message.value
                logger.info(f"Received message from topic '{INPUT_TOPIC}': {task}")

                text = task.get("text", "")
                entities = task.get("entities", [])
                chunks = self.chunk_text(text)

                # Process each chunk and send results to the output topic
                for chunk in chunks:
                    processed_result = self.process_chunk(chunk, entities)
                    self.kafka_producer.send(OUTPUT_TOPIC, processed_result)
                    logger.info(f"Sent processed chunk to topic '{OUTPUT_TOPIC}'.")
            except Exception as e:
                logger.error(f"Failed to process message: {e}")

    def add_routes(self):
        @self.app.route("/health", methods=["GET"])
        def health():
            try:
                return jsonify({"status": "healthy"}), 200
            except Exception as e:
                return jsonify({"status": "unhealthy", "error": str(e)}), 500

        @self.app.route("/analyze", methods=["POST"])
        def analyze():
            try:
                req_data = request.get_json()
                text = req_data.get("text", "")
                entities = req_data.get("entities", [])
                if not text:
                    return jsonify({"error": "No text provided"}), 400

                # Send the text and entities to Kafka for processing
                task_data = {"text": text, "entities": entities, "timestamp": datetime.now().isoformat()}
                self.kafka_producer.send(INPUT_TOPIC, task_data)
                return jsonify({"message": "Text sent for analysis"}), 202
            except Exception as e:
                logger.error(f"Error in analyze route: {e}")
                return jsonify({"error": str(e)}), 500

        @self.app.route("/analyze/result/<task_id>", methods=["GET"])
        def get_analyze_result(task_id):
            try:
                # Simulate fetching the result from Kafka (assuming results are stored in OUTPUT_TOPIC)
                consumer = KafkaConsumer(
                    OUTPUT_TOPIC,
                    bootstrap_servers=[KAFKA_BROKER],
                    group_id="result-consumer-group",
                    value_deserializer=lambda v: json.loads(v.decode("utf-8")),
                    auto_offset_reset="earliest"
                )
                results = []
                for message in consumer:
                    results.append(message.value)
                    if len(results) >= 10:  # Limit results to 10 messages
                        break
                return jsonify({"task_id": task_id, "results": results}), 200
            except Exception as e:
                logger.error(f"Error in get_analyze_result: {e}")
                return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    server = Server()
    server.app.run(host="0.0.0.0", port=int(os.environ.get("PORT", DEFAULT_PORT)))
