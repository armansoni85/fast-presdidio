from kafka import KafkaConsumer, TopicPartition
from datetime import datetime, timedelta
import subprocess
import time

BROKERS = ["10.158.9.101:9092", "10.158.9.102:9092"]
TOPIC = "presidio-input"
CONSUMER_GROUP = "test-consumer-group"

def get_partitions(topic):
    consumer = KafkaConsumer(bootstrap_servers=BROKERS)
    partitions = consumer.partitions_for_topic(topic)
    consumer.close()
    if partitions is None:
        raise Exception(f"Topic '{topic}' not found.")
    return list(partitions)

def get_offsets(topic):
    consumer = KafkaConsumer(bootstrap_servers=BROKERS)
    partitions = get_partitions(topic)
    topic_partitions = [TopicPartition(topic, p) for p in partitions]

    beginning = consumer.beginning_offsets(topic_partitions)
    end = consumer.end_offsets(topic_partitions)
    consumer.close()

    return beginning, end

def get_offset_for_time(consumer, topic_partitions, timestamp):
    time_dict = {tp: timestamp for tp in topic_partitions}
    offsets = consumer.offsets_for_times(time_dict)
    return {tp: offsets[tp].offset if offsets[tp] else None for tp in topic_partitions}

def get_lag():
    cmd = [
        "kafka-consumer-groups.sh",
        "--bootstrap-server", BROKERS[0],
        "--describe",
        "--group", CONSUMER_GROUP
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("Error:", result.stderr)
        return -1

    lag_total = 0
    for line in result.stdout.splitlines():
        if line.strip().startswith(CONSUMER_GROUP) and TOPIC in line:
            parts = line.split()
            lag = int(parts[5])
            lag_total += lag
    return lag_total

def main():
    print("🔍 Checking Kafka message status...\n")

    consumer = KafkaConsumer(bootstrap_servers=BROKERS)
    partitions = get_partitions(TOPIC)
    topic_partitions = [TopicPartition(TOPIC, p) for p in partitions]

    beginning, end = get_offsets(TOPIC)
    total_produced = sum(end[tp] - beginning[tp] for tp in end)

    # Time-based offset calculations
    now = datetime.utcnow()
    today_start = int(datetime(now.year, now.month, now.day).timestamp() * 1000)
    yesterday_start = int((datetime(now.year, now.month, now.day) - timedelta(days=1)).timestamp() * 1000)

    today_offsets = get_offset_for_time(consumer, topic_partitions, today_start)
    yesterday_offsets = get_offset_for_time(consumer, topic_partitions, yesterday_start)

    consumer.close()

    produced_today = 0
    produced_yesterday = 0

    for tp in topic_partitions:
        if today_offsets[tp] is not None and end[tp] is not None:
            produced_today += end[tp] - today_offsets[tp]
        if yesterday_offsets[tp] is not None and today_offsets[tp] is not None:
            produced_yesterday += today_offsets[tp] - yesterday_offsets[tp]

    lag = get_lag()
    if lag < 0:
        return
    processed = total_produced - lag

    print(f"📦 Topic: {TOPIC}")
    print(f"✅ Total produced: {total_produced}")
    print(f"⏳ In queue (lag): {lag}")
    print(f"🟢 Processed: {processed}")
    print(f"\n📆 Messages produced today: {produced_today}")
    print(f"📆 Messages produced yesterday: {produced_yesterday}")

if __name__ == "__main__":
    main()

