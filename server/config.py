import os


class Config:

    # Flask
    SECRET_KEY = os.environ.get(
        "SENTINELX_SECRET_KEY",
        "change-this-development-key"
    )

    # MongoDB
    MONGO_URI = os.environ.get(
        "MONGO_URI",
        "mongodb://localhost:27017/"
    )

    DATABASE_NAME = "sentinelx"

    # Server
    HOST = "0.0.0.0"
    PORT = 5000
    DEBUG = False

    # Socket.IO
    CORS_ALLOWED_ORIGINS = ["http://localhost:5000"]

    # Agent monitoring
    HEARTBEAT_INTERVAL = 30
    AGENT_TIMEOUT = 90

    # Event limits
    MAX_EVENTS_PER_PAGE = 200