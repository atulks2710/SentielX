import uuid
from datetime import datetime, timezone

import socketio
from pymongo import MongoClient


# Test configuration
SERVER_URL = "http://127.0.0.1:5000"
MONGO_URL = "mongodb://localhost:27017"
DATABASE_NAME = "sentinelx"

TEST_PC = "SENTINELX_DUPLICATE_TEST"
EVENT_ID = str(uuid.uuid4())


# Test heartbeat data
heartbeat_data = {
    "event_id": EVENT_ID,
    "pc_name": TEST_PC,
    "ip_address": "127.0.0.1",
    "user": "TEST_USER",
    "os": "Windows",
    "os_version": "Test",
    "processor": "Test Processor",
    "cpu_usage": 10,
    "memory_usage": 30,
    "memory_total_gb": 8,
    "disk_usage": 40,
    "time": datetime.now(timezone.utc).isoformat()
}


client = socketio.Client()
mongo = MongoClient(MONGO_URL)

db = mongo[DATABASE_NAME]
system_logs = db["system_logs"]
clients = db["clients"]


try:

    print("\nConnecting to SentinelX server...")

    client.connect(SERVER_URL)

    print("\nSending heartbeat for the first time...")

    response1 = client.call(
        "heartbeat",
        heartbeat_data,
        timeout=10
    )

    print("First response:", response1)

    print("\nSending the SAME heartbeat again...")

    response2 = client.call(
        "heartbeat",
        heartbeat_data,
        timeout=10
    )

    print("Second response:", response2)

    # Check MongoDB
    count = system_logs.count_documents({
        "event_id": EVENT_ID
    })

    print("\nMongoDB records found:", count)

    if (
        response1.get("success")
        and response2.get("success")
        and count == 1
    ):
        print("\nSUCCESS: Duplicate protection is working!")

    else:
        print("\nFAILED: Duplicate protection needs investigation.")

finally:

    if client.connected:
        client.disconnect()

    # Remove test records
    system_logs.delete_many({"event_id": EVENT_ID})
    clients.delete_many({"pc_name": TEST_PC})

    mongo.close()

    print("\nTest records cleaned up.")