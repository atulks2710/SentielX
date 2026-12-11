import os

from datetime import datetime, timezone, timedelta

from flask import Blueprint, jsonify, request

from server.database import get_collection


endpoints_bp = Blueprint(
    "endpoints",
    __name__,
    url_prefix="/api/endpoints"
)

HEARTBEAT_TIMEOUT_SECONDS = 90
MAX_MONITORED_FOLDERS = 50


# ==========================================
# GET ALL ENDPOINTS
# ==========================================

@endpoints_bp.route("/", methods=["GET"])
def get_endpoints():

    try:

        clients = get_collection("clients")

        now = datetime.now(timezone.utc)

        offline_threshold = now - timedelta(
            seconds=HEARTBEAT_TIMEOUT_SECONDS
        )

        result = clients.update_many(
            {
                "status": "ONLINE",
                "$or": [
                    {"last_seen": {"$lt": offline_threshold}},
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
                f"[ENDPOINT MONITOR] "
                f"{result.modified_count} endpoint(s) marked OFFLINE"
            )

        endpoint_list = list(
            clients.find({}, {"_id": 0})
            .sort("pc_name", 1)
        )

        online_count = sum(
            1 for endpoint in endpoint_list
            if endpoint.get("status") == "ONLINE"
        )

        offline_count = len(endpoint_list) - online_count

        return jsonify({

            "success": True,
            "total_endpoints": len(endpoint_list),
            "online": online_count,
            "offline": offline_count,
            "data": endpoint_list

        })

    except Exception as error:

        print(f"[ENDPOINT ERROR] {error}")

        return jsonify({
            "success": False,
            "error": str(error)
        }), 500


# ==========================================
# GET MONITORING CONFIGURATION
# ==========================================

@endpoints_bp.route(
    "/<pc_name>/monitoring",
    methods=["GET"]
)
def get_monitoring_config(pc_name):

    try:

        clients = get_collection("clients")

        endpoint = clients.find_one(
            {"pc_name": pc_name},
            {
                "_id": 0,
                "pc_name": 1,
                "monitoring": 1
            }
        )

        if not endpoint:

            return jsonify({
                "success": False,
                "error": "Endpoint not found"
            }), 404

        monitoring = endpoint.get("monitoring", {
            "enabled": True,
            "folders": []
        })

        return jsonify({

            "success": True,
            "pc_name": pc_name,
            "monitoring": monitoring

        })

    except Exception as error:

        print(f"[MONITORING CONFIG ERROR] {error}")

        return jsonify({
            "success": False,
            "error": str(error)
        }), 500


# ==========================================
# UPDATE MONITORING CONFIGURATION
# ==========================================

@endpoints_bp.route(
    "/<pc_name>/monitoring",
    methods=["PUT"]
)
def update_monitoring_config(pc_name):

    try:

        clients = get_collection("clients")

        endpoint = clients.find_one({
            "pc_name": pc_name
        })

        if not endpoint:

            return jsonify({
                "success": False,
                "error": "Endpoint not found"
            }), 404

        data = request.get_json(silent=True)

        if not isinstance(data, dict):

            return jsonify({
                "success": False,
                "error": "Invalid JSON request"
            }), 400

        enabled = data.get("enabled")
        folders = data.get("folders")

        if not isinstance(enabled, bool):

            return jsonify({
                "success": False,
                "error": "Monitoring enabled must be true or false"
            }), 400

        if not isinstance(folders, list):

            return jsonify({
                "success": False,
                "error": "Folders must be a list"
            }), 400

        if len(folders) > MAX_MONITORED_FOLDERS:

            return jsonify({
                "success": False,
                "error": "Maximum of 50 folders allowed"
            }), 400

        validated_folders = []
        seen_paths = set()

        for folder in folders:

            if not isinstance(folder, dict):

                return jsonify({
                    "success": False,
                    "error": "Invalid folder entry"
                }), 400

            name = folder.get("name")
            path = folder.get("path")
            folder_enabled = folder.get("enabled")

            if not isinstance(name, str) or not name.strip():

                return jsonify({
                    "success": False,
                    "error": "Folder name is required"
                }), 400

            if not isinstance(path, str) or not path.strip():

                return jsonify({
                    "success": False,
                    "error": "Folder path is required"
                }), 400

            if not os.path.isabs(path):

                return jsonify({
                    "success": False,
                    "error": f"Folder path must be absolute: {path}"
                }), 400

            if not isinstance(folder_enabled, bool):

                return jsonify({
                    "success": False,
                    "error": "Folder enabled must be true or false"
                }), 400

            normalized_path = os.path.normcase(
                os.path.normpath(path)
            )

            if normalized_path in seen_paths:

                return jsonify({
                    "success": False,
                    "error": "Duplicate folder path"
                }), 400

            seen_paths.add(normalized_path)

            validated_folders.append({

                "name": name.strip(),
                "path": os.path.normpath(path),
                "enabled": folder_enabled

            })

        # --------------------------------------
        # SAVE CONFIGURATION TO MONGODB
        # --------------------------------------

        monitoring_config = {
            "enabled": enabled,
            "folders": validated_folders
        }

        clients.update_one(
            {"pc_name": pc_name},
            {
                "$set": {
                    "monitoring": monitoring_config,
                    "monitoring_updated_at": datetime.now(timezone.utc)
                }
            }
        )

        print(
            f"[MONITORING CONFIG] Updated configuration "
            f"for {pc_name}"
        )

        # --------------------------------------
        # SEND LIVE UPDATE TO CONNECTED AGENT
        # --------------------------------------

        notification_sent = False

        try:

            from flask import current_app

            socketio = current_app.extensions.get("socketio")

            if socketio and hasattr(
                socketio,
                "notify_monitoring_config"
            ):

                notification_sent = (
                    socketio.notify_monitoring_config(
                        pc_name,
                        monitoring_config
                    )
                )

            else:

                print(
                    "[MONITORING CONFIG] "
                    "Live notification function unavailable"
                )

        except Exception as notification_error:

            print(
                "[MONITORING NOTIFICATION ERROR] "
                f"{notification_error}"
            )

        # --------------------------------------
        # RESPONSE
        # --------------------------------------

        return jsonify({

            "success": True,

            "message": "Monitoring configuration saved",

            "pc_name": pc_name,

            "notification_sent": notification_sent,

            "monitoring": monitoring_config

        })

    except Exception as error:

        print(f"[MONITORING CONFIG ERROR] {error}")

        return jsonify({
            "success": False,
            "error": str(error)
        }), 500