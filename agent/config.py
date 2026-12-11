import os
from pathlib import Path

# ==========================================
# SENTINELX AGENT CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

# Server Configuration
SERVER_URL = "http://127.0.0.1:5000"

# Agent Information
AGENT_NAME = "SentinelX Agent"
AGENT_VERSION = "1.0.0"

# Monitoring Intervals (seconds)
USB_SCAN_INTERVAL = 3
PROCESS_SCAN_INTERVAL = 2
SYSTEM_SCAN_INTERVAL = 30

# Communication
HEARTBEAT_INTERVAL = 30
RECONNECT_INTERVAL = 5
CONNECTION_TIMEOUT = 5

# Event Queue
QUEUE_FILE = BASE_DIR / "pending_logs.json"
MAX_QUEUE_SIZE = 10000

# Logging
LOG_LEVEL = "INFO"

# Monitoring Configuration
MONITOR_DESKTOP = True
MONITOR_DOCUMENTS = True
MONITOR_DOWNLOADS = True

# ==========================================
# DEVICE INFORMATION
# ==========================================

def get_pc_name():
    import socket
    return socket.gethostname()


def get_local_ip():
    import socket

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip

    except OSError:
        return "Unknown"