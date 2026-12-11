from flask import Flask, jsonify, render_template
from flask_socketio import SocketIO

from datetime import datetime, timezone, timedelta

from server.config import Config
from server.database import connect_database, get_collection

# Import socket event handlers
from server.handlers.agent_handler import register_agent
from server.handlers.usb_handler import register_usb_handler
from server.handlers.file_handler import register_file_handler
from server.handlers.process_handler import register_process_handler
from server.handlers.monitoring_handler import register_monitoring_handler
from server.handlers.response_handler import register_response_handler

# Import API routes
from server.routes.logs import logs_bp
from server.routes.endpoints import endpoints_bp
from server.routes.system import system_bp
from server.routes.alerts import alerts_bp
from server.routes.dashboard import dashboard_bp
from server.routes.agents import agents_bp
from server.routes.usb import usb_bp
from server.routes.files import files_bp
from server.routes.processes import processes_bp
from server.routes.auth import auth_bp

# --------------------------------------------------
# 1. Initialize Flask application
# --------------------------------------------------

app = Flask(__name__)
import os
import secrets

app.config["SECRET_KEY"] = os.environ.get(
    "SENTINELX_SESSION_SECRET"
) or secrets.token_hex(32)

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False
app.config["SECRET_KEY"] = Config.SECRET_KEY


# --------------------------------------------------
# 2. Register API blueprints
# --------------------------------------------------

app.register_blueprint(logs_bp)
app.register_blueprint(endpoints_bp)
app.register_blueprint(system_bp)
app.register_blueprint(alerts_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(agents_bp)
app.register_blueprint(usb_bp)
app.register_blueprint(files_bp)
app.register_blueprint(processes_bp)
app.register_blueprint(auth_bp)

# --------------------------------------------------
# 3. Initialize SocketIO
# --------------------------------------------------

socketio = SocketIO(
    app,
    cors_allowed_origins=Config.CORS_ALLOWED_ORIGINS
)

# Make SocketIO accessible to Flask routes
app.extensions["socketio"] = socketio


# --------------------------------------------------
# 4. Connect to MongoDB
# --------------------------------------------------

connect_database()


# --------------------------------------------------
# 5. Register SocketIO event handlers
# --------------------------------------------------

register_agent(socketio)
register_usb_handler(socketio)
register_file_handler(socketio)
register_process_handler(socketio)
register_monitoring_handler(socketio)
register_response_handler(socketio)

# --------------------------------------------------
# 6. Background Endpoint Monitor
# --------------------------------------------------

def monitor_endpoint_heartbeats():

    clients = get_collection("clients")

    timeout_seconds = 90

    print("[MONITOR] Background endpoint monitoring started")

    while True:

        try:

            threshold = datetime.now(timezone.utc) - timedelta(
                seconds=timeout_seconds
            )

            result = clients.update_many(
                {
                    "status": "ONLINE",
                    "$or": [
                        {"last_seen": {"$lt": threshold}},
                        {"last_seen": {"$exists": False}},
                        {"last_seen": None}
                    ]
                },
                {
                    "$set": {
                        "status": "OFFLINE"
                    }
                }
            )

            if result.modified_count > 0:

                print(
                    f"[MONITOR] "
                    f"{result.modified_count} endpoint(s) marked OFFLINE"
                )

                offline_endpoints = clients.find(
                    {"status": "OFFLINE"},
                    {"_id": 0, "pc_name": 1}
                )

                for endpoint in offline_endpoints:

                    socketio.emit(
                        "agent_status",
                        {
                            "pc_name": endpoint["pc_name"],
                            "status": "OFFLINE"
                        }
                    )

        except Exception as error:

            print(f"[MONITOR ERROR] {error}")

        socketio.sleep(15)


# --------------------------------------------------
# 7. Dashboard Routes
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("home.html")


@app.route("/agents")
def agents_page():
    return render_template("agents.html")


@app.route("/usb")
def usb_page():
    return render_template("usb_logs.html")


@app.route("/files")
def files_page():
    return render_template("file_logs.html")


@app.route("/alerts")
def alerts_page():
    return render_template("alerts.html")


@app.route("/processes")
def processes_page():
    return render_template("process_logs.html")


@app.route("/system")
def system_page():
    return render_template("system.html")


@app.route("/logs")
def logs_page():
    return render_template("logs.html")


# --------------------------------------------------
# 8. Server Health
# --------------------------------------------------

@app.route("/health")
def health():

    return jsonify({
        "status": "healthy",
        "database": "connected",
        "server": "running"
    })


# --------------------------------------------------
# 9. Run SentinelX Server
# --------------------------------------------------

if __name__ == "__main__":

    print("=" * 50)
    print("       SENTINELX SIEM SERVER")
    print("=" * 50)

    print("[+] Starting Flask server...")
    print("[+] MongoDB connection initialized")

    print("[+] Agent handler registered")
    print("[+] USB handler registered")
    print("[+] File handler registered")
    print("[+] Process handler registered")
    print("[+] Monitoring handler registered")

    print("[+] Live monitoring configuration enabled")
    print("[+] Endpoint monitoring configured")
    print("[+] Response handler registered")
    print("[+] Server URL: http://127.0.0.1:5000")

    print("=" * 50)

    socketio.start_background_task(
        monitor_endpoint_heartbeats
    )

    socketio.run(
        app,
        host="0.0.0.0",
        port=5000,
        debug=True,
        use_reloader=False,
        allow_unsafe_werkzeug=True
    )