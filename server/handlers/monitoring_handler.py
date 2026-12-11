from datetime import datetime, timezone

from flask import request

from server.database import get_collection
from server.handlers.agent_handler import (
    connected_agents,
    get_connected_agent
)


def register_monitoring_handler(socketio):

    clients = get_collection("clients")

    # ==========================================
    # AGENT REQUESTS MONITORING CONFIGURATION
    # ==========================================

    @socketio.on("get_monitoring_config")
    def handle_monitoring_config_request():

        pc_name = get_connected_agent(request.sid)

        if not pc_name:
            return {
                "success": False,
                "message": "Agent is not registered"
            }

        endpoint = clients.find_one(
            {"pc_name": pc_name},
            {"_id": 0, "monitoring": 1}
        )

        if not endpoint:
            return {
                "success": False,
                "message": "Endpoint not found"
            }

        monitoring = endpoint.get(
            "monitoring",
            {
                "enabled": True,
                "folders": []
            }
        )

        return {
            "success": True,
            "pc_name": pc_name,
            "monitoring": monitoring
        }

    # ==========================================
    # AGENT REPORTS ACTUAL MONITORED FOLDERS
    # ==========================================

    @socketio.on("monitoring_status")
    def handle_monitoring_status(data):

        pc_name = get_connected_agent(request.sid)

        if not pc_name:
            return {
                "success": False,
                "message": "Agent is not registered"
            }

        if not isinstance(data, dict):
            return {
                "success": False,
                "message": "Invalid monitoring status"
            }

        enabled = data.get("enabled")

        folders = data.get("folders")

        if not isinstance(enabled, bool):
            return {
                "success": False,
                "message": "Invalid monitoring status"
            }

        if not isinstance(folders, list) or len(folders) > 50:
            return {
                "success": False,
                "message": "Invalid folder list"
            }

        active_folders = []

        for folder in folders:

            if not isinstance(folder, dict):
                continue

            name = folder.get("name")
            path = folder.get("path")

            if not isinstance(name, str) or not isinstance(path, str):
                continue

            if not name.strip() or not path.strip():
                continue

            active_folders.append({
                "name": name.strip(),
                "path": path.strip(),
                "enabled": True
            })

        now = datetime.now(timezone.utc)

        result = clients.update_one(
            {"pc_name": pc_name},
            {
                "$set": {
                    "monitoring.active_folders": active_folders,
                    "monitoring.active_folder_count": len(active_folders),
                    "monitoring.runtime_enabled": enabled,
                    "monitoring_status_updated_at": now
                }
            }
        )

        if result.matched_count == 0:
            return {
                "success": False,
                "message": "Endpoint not found"
            }

        print(
            f"[MONITORING] {pc_name}: "
            f"{len(active_folders)} active folder(s) reported"
        )

        return {
            "success": True,
            "message": "Monitoring status saved",
            "active_folder_count": len(active_folders)
        }

    # ==========================================
    # SEND UPDATED CONFIGURATION TO AGENT
    # ==========================================

    def notify_agent(pc_name, monitoring):

        matching_sessions = [
            session_id
            for session_id, connected_pc in connected_agents.items()
            if connected_pc == pc_name
        ]

        if not matching_sessions:

            print(
                f"[MONITORING] Agent {pc_name} is offline. "
                "Configuration saved for next connection."
            )

            return False

        for session_id in matching_sessions:

            socketio.emit(
                "monitoring_config_updated",
                {
                    "pc_name": pc_name,
                    "monitoring": monitoring
                },
                to=session_id
            )

        return True

    socketio.notify_monitoring_config = notify_agent

    print("[HANDLER] Monitoring handler registered")