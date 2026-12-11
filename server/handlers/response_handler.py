from datetime import datetime, timezone
from uuid import uuid4

from flask import request
from pymongo.errors import DuplicateKeyError

from server.database import get_collection
from server.handlers.agent_handler import connected_agents


# ==========================================
# CONSTANTS
# ==========================================

ALLOWED_COMMANDS = {
    "LOCK",
    "UNLOCK"
}


# ==========================================
# HELPER: FIND CONNECTED AGENT SESSION
# ==========================================

def get_agent_session(pc_name):

    for session_id, connected_pc in connected_agents.items():

        if connected_pc == pc_name:
            return session_id

    return None


# ==========================================
# SEND RESPONSE COMMAND
# ==========================================

def send_response_command(socketio, pc_name, command, requested_by):

    command = str(command).upper().strip()

    if command not in ALLOWED_COMMANDS:

        return {
            "success": False,
            "message": "Unsupported response command"
        }

    if not pc_name:

        return {
            "success": False,
            "message": "Computer name is required"
        }

    if not requested_by:

        return {
            "success": False,
            "message": "Administrator identity is required"
        }

    commands = get_collection("commands")

    now = datetime.now(timezone.utc)

    session_id = get_agent_session(pc_name)

    command_id = str(uuid4())

    record = {
        "command_id": command_id,
        "pc_name": pc_name,
        "command": command,
        "requested_by": requested_by,
        "status": "PENDING",
        "created_at": now,
        "updated_at": now,
        "completed_at": None,
        "message": None
    }

    try:

        commands.insert_one(record)

    except DuplicateKeyError:

        return {
            "success": False,
            "message": "Command ID collision. Please retry."
        }

    except Exception:

        return {
            "success": False,
            "message": "Unable to save response command"
        }

    if not session_id:

        commands.update_one(
            {"command_id": command_id},
            {
                "$set": {
                    "status": "FAILED",
                    "message": "Endpoint is offline",
                    "updated_at": datetime.now(timezone.utc),
                    "completed_at": datetime.now(timezone.utc)
                }
            }
        )

        return {
            "success": False,
            "command_id": command_id,
            "message": "Endpoint is offline"
        }

    payload = {
        "command_id": command_id,
        "command": command,
        "pc_name": pc_name,
        "issued_at": now.isoformat()
    }

    try:

        socketio.emit(
            "response_command",
            payload,
            to=session_id
        )

        commands.update_one(
            {"command_id": command_id},
            {
                "$set": {
                    "status": "SENT",
                    "sent_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc)
                }
            }
        )

        return {
            "success": True,
            "command_id": command_id,
            "status": "SENT",
            "message": "Response command sent"
        }

    except Exception as error:

        commands.update_one(
            {"command_id": command_id},
            {
                "$set": {
                    "status": "FAILED",
                    "message": str(error),
                    "updated_at": datetime.now(timezone.utc),
                    "completed_at": datetime.now(timezone.utc)
                }
            }
        )

        return {
            "success": False,
            "command_id": command_id,
            "message": "Failed to send response command"
        }


# ==========================================
# REGISTER RESPONSE HANDLER
# ==========================================

def register_response_handler(socketio):

    commands = get_collection("commands")
    response_logs = get_collection("response_logs")

    # ======================================
    # AGENT COMMAND ACKNOWLEDGEMENT
    # ======================================

    @socketio.on("response_command_ack")
    def handle_response_command_ack(data):

        data = data or {}

        command_id = data.get("command_id")
        command = str(data.get("command", "")).upper().strip()
        pc_name = data.get("pc_name")

        if not command_id or not pc_name:

            return {
                "success": False,
                "message": "Command ID and computer name are required"
            }

        if command not in ALLOWED_COMMANDS:

            return {
                "success": False,
                "message": "Invalid response command"
            }

        # Verify the acknowledgement came from
        # the registered session for this endpoint.

        registered_pc = connected_agents.get(request.sid)

        if registered_pc != pc_name:

            return {
                "success": False,
                "message": "Endpoint session validation failed"
            }

        command_record = commands.find_one({
            "command_id": command_id,
            "pc_name": pc_name,
            "command": command
        })

        if not command_record:

            return {
                "success": False,
                "message": "Unknown response command"
            }

        # Do not process duplicate acknowledgements.

        if command_record.get("status") in {
            "SUCCESS",
            "FAILED"
        }:

            return {
                "success": True,
                "message": "Command acknowledgement already processed"
            }

        success = data.get("success") is True

        status = "SUCCESS" if success else "FAILED"

        now = datetime.now(timezone.utc)

        message = str(
            data.get("message", "")
        )[:500]

        try:

            commands.update_one(
                {
                    "command_id": command_id,
                    "status": {
                        "$in": ["PENDING", "SENT"]
                    }
                },
                {
                    "$set": {
                        "status": status,
                        "message": message,
                        "updated_at": now,
                        "completed_at": now
                    }
                }
            )

            response_record = {

                "command_id": command_id,

                "pc_name": pc_name,

                "command": command,

                "status": status,

                "message": message,

                "requested_by": command_record.get(
                    "requested_by"
                ),

                "time": now,

                "source": "endpoint_agent"
            }

            response_logs.insert_one(response_record)

            print(
                f"[RESPONSE] {pc_name} | "
                f"{command} | {status}"
            )

            # Notify dashboard clients.

            socketio.emit(
                "response_update",
                {
                    "command_id": command_id,
                    "pc_name": pc_name,
                    "command": command,
                    "status": status,
                    "message": message
                }
            )

            return {
                "success": True,
                "command_id": command_id,
                "status": status,
                "message": "Response acknowledgement recorded"
            }

        except Exception as error:

            print(
                f"[RESPONSE ACK ERROR] {error}"
            )

            return {
                "success": False,
                "message": "Unable to record command acknowledgement"
            }

    print("[HANDLER] Response handler registered")