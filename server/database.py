from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from datetime import datetime, timezone
import logging

from .config import Config


# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("SentinelX.Database")


# ==========================================
# MONGODB CONNECTION
# ==========================================

mongo_client = None
db = None


def connect_database():

    global mongo_client, db

    try:

        mongo_client = MongoClient(
            Config.MONGO_URI,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            socketTimeoutMS=10000
        )

        # Verify MongoDB connection
        mongo_client.admin.command("ping")

        db = mongo_client[Config.DATABASE_NAME]

        logger.info("MongoDB connected successfully")
        logger.info("Database: %s", Config.DATABASE_NAME)

        initialize_collections()

        return db

    except (ConnectionFailure, ServerSelectionTimeoutError) as error:

        logger.error("MongoDB connection failed: %s", error)

        mongo_client = None
        db = None

        raise

    except Exception:

        if mongo_client is not None:
            mongo_client.close()

        mongo_client = None
        db = None

        logger.exception("Unexpected database initialization error")
        raise


# ==========================================
# COLLECTION INITIALIZATION
# ==========================================

def initialize_collections():

    if db is None:
        raise RuntimeError("Database is not connected")

    collections = [
        "clients",
        "usb_logs",
        "approved_usb",
        "file_logs",
        "process_logs",
        "system_logs",
        "alerts",
        "incidents",
        "response_logs",
        "commands"
    ]

    existing = set(db.list_collection_names())

    for collection_name in collections:

        if collection_name not in existing:
            db.create_collection(collection_name)

            logger.info(
                "Created collection: %s",
                collection_name
            )

    create_indexes()

    logger.info("All collections initialized")


# ==========================================
# DATABASE INDEXES
# ==========================================

def create_indexes():

    # ======================================
    # ENDPOINT INDEXES
    # ======================================

    db.clients.create_index(
        [("pc_name", ASCENDING)],
        unique=True
    )

    db.clients.create_index(
        [("status", ASCENDING)]
    )

    # ======================================
    # USB INDEXES
    # ======================================

    db.usb_logs.create_index(
        [("pc_name", ASCENDING)]
    )

    db.usb_logs.create_index(
        [("time", DESCENDING)]
    )

    db.usb_logs.create_index(
        [("event_id", ASCENDING)],
        unique=True,
        partialFilterExpression={
            "event_id": {"$type": "string"}
        },
        name="unique_usb_event_id"
    )

    db.approved_usb.create_index(
        [
            ("vid", ASCENDING),
            ("pid", ASCENDING),
            ("serial", ASCENDING)
        ],
        unique=True
    )

    # ======================================
    # FILE INDEXES
    # ======================================

    db.file_logs.create_index(
        [("pc_name", ASCENDING)]
    )

    db.file_logs.create_index(
        [("time", DESCENDING)]
    )

    db.file_logs.create_index(
        [("event_id", ASCENDING)],
        unique=True,
        partialFilterExpression={
            "event_id": {"$type": "string"}
        },
        name="unique_file_event_id"
    )

    # ======================================
    # PROCESS INDEXES
    # ======================================

    db.process_logs.create_index(
        [("pc_name", ASCENDING)]
    )

    db.process_logs.create_index(
        [("time", DESCENDING)]
    )

    db.process_logs.create_index(
        [("event_id", ASCENDING)],
        unique=True,
        partialFilterExpression={
            "event_id": {"$type": "string"}
        },
        name="unique_process_event_id"
    )

    # ======================================
    # SYSTEM MONITORING INDEXES
    # ======================================

    db.system_logs.create_index(
        [("pc_name", ASCENDING), ("time", DESCENDING)]
    )

    db.system_logs.create_index(
        [("event_id", ASCENDING)],
        unique=True,
        partialFilterExpression={
            "event_id": {"$type": "string"}
        },
        name="unique_heartbeat_event_id"
    )

    # ======================================
    # ALERT INDEXES
    # ======================================

    db.alerts.create_index(
        [("severity", ASCENDING)]
    )

    db.alerts.create_index(
        [("time", DESCENDING)]
    )

    db.alerts.create_index(
        [("status", ASCENDING)]
    )

    # ======================================
    # INCIDENT INDEXES
    # ======================================

    db.incidents.create_index(
        [("status", ASCENDING)]
    )

    db.incidents.create_index(
        [("created_at", DESCENDING)]
    )

    # ======================================
    # RESPONSE LOGS
    # ======================================

    db.response_logs.create_index(
        [("pc_name", ASCENDING)]
    )

    db.response_logs.create_index(
        [("time", DESCENDING)]
    )

    # ======================================
    # COMMANDS
    # ======================================

    db.commands.create_index(
        [("command_id", ASCENDING)],
        unique=True
    )

    db.commands.create_index(
        [("status", ASCENDING)]
    )

    logger.info("Database indexes created successfully")

# ==========================================
# GET DATABASE
# ==========================================

def get_database():

    if db is None:
        raise RuntimeError(
            "Database is not initialized. "
            "Call connect_database() first."
        )

    return db


# ==========================================
# GET COLLECTION
# ==========================================

def get_collection(collection_name):

    database = get_database()

    return database[collection_name]


# ==========================================
# DATABASE HEALTH CHECK
# ==========================================

def database_health():

    try:

        if mongo_client is None:
            return {
                "status": "DISCONNECTED",
                "message": "MongoDB client is unavailable"
            }

        mongo_client.admin.command("ping")

        return {
            "status": "CONNECTED",
            "database": Config.DATABASE_NAME
        }

    except Exception as error:

        logger.error("Database health check failed: %s", error)

        return {
            "status": "DISCONNECTED",
            "message": str(error)
        }


# ==========================================
# CLOSE DATABASE
# ==========================================

def close_database():

    global mongo_client, db

    if mongo_client is not None:

        mongo_client.close()

        mongo_client = None
        db = None

        logger.info("MongoDB connection closed")


# ==========================================
# UTC TIMESTAMP
# ==========================================

def get_current_time():

    return datetime.now(timezone.utc)