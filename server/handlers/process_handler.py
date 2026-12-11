
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from server.database import get_collection
from server.detection.engine import evaluate_event


def register_process_handler(socketio):

    process_logs = get_collection("process_logs")

    ALLOWED_ACTIONS = {
        "OPENED",
        "CLOSED"
    }

    @socketio.on("process_event")
    def handle_process_event(data):

        data = data or {}

        event_id = data.get("event_id")

        try:

            # ----------------------------------------
            # DUPLICATE EVENT PROTECTION
            # ----------------------------------------

            if event_id:

                existing = process_logs.find_one({
                    "event_id": event_id
                })

                if existing:

                    return {
                        "success": True,
                        "event_id": event_id,
                        "message": "Already processed"
                    }

            # ----------------------------------------
            # EXTRACT PROCESS INFORMATION
            # ----------------------------------------

            pc_name = data.get(
                "pc_name",
                "Unknown"
            )

            action = str(
                data.get("action", "")
            ).upper()

            if action not in ALLOWED_ACTIONS:

                print(
                    f"[PROCESS] Invalid action received: {action}"
                )

                return {
                    "success": False,
                    "event_id": event_id,
                    "message": "Invalid process action"
                }

            process_name = data.get("process_name")
            app_name = data.get("app_name")

            current_time = datetime.now(timezone.utc)

            # ----------------------------------------
            # STANDARDIZED PROCESS RECORD
            # ----------------------------------------

            process_record = {

                "event_id": event_id,

                "event_type": f"PROCESS_{action}",

                "action": action,

                "source": data.get(
                    "source",
                    "AGENT"
                ),

                "pc_name": pc_name,

                "ip_address": data.get(
                    "ip_address"
                ),

                # Application information

                "process_name": process_name,

                "app_name": app_name,

                "process_type": data.get(
                    "process_type",
                    "UNKNOWN_PROCESS"
                ),

                # Process identification

                "pid": data.get("pid"),

                "parent_pid": data.get(
                    "parent_pid"
                ),

                "parent_process": data.get(
                    "parent_process",
                    "Unknown"
                ),

                # User information

                "user": data.get(
                    "user",
                    "Unknown"
                ),

                # Executable information

                "path": data.get(
                    "path",
                    ""
                ),

                "cmdline": data.get(
                    "cmdline",
                    ""
                ),

                "sha256": data.get(
                    "sha256",
                    ""
                ),

                # Process timing

                "start_time": data.get(
                    "start_time"
                ),

                "agent_timestamp": data.get(
                    "time"
                ),

                "timestamp": current_time,

                "time": current_time

            }

            process_logs.insert_one(process_record)

            print(
                f"[PROCESS] {action} | "
                f"PC: {pc_name} | "
                f"Process: {process_name} | "
                f"PID: {data.get('pid')} | "
                f"Type: {data.get('process_type', 'UNKNOWN_PROCESS')}"
            )

            # ----------------------------------------
            # SECURITY DETECTION ENGINE
            # ----------------------------------------

            if action == "OPENED":

                detection_data = {

                    "event_id": event_id,

                    "pc_name": pc_name,

                    "ip_address": data.get(
                        "ip_address"
                    ),

                    "process_name": process_name,

                    "app_name": app_name,

                    "process_type": data.get(
                        "process_type",
                        "UNKNOWN_PROCESS"
                    ),

                    "pid": data.get("pid"),

                    "parent_pid": data.get(
                        "parent_pid"
                    ),

                    "parent_process": data.get(
                        "parent_process",
                        "Unknown"
                    ),

                    "user": data.get("user"),

                    "path": data.get(
                        "path",
                        ""
                    ),

                    "cmdline": data.get(
                        "cmdline",
                        ""
                    ),

                    "sha256": data.get(
                        "sha256",
                        ""
                    ),

                    "start_time": data.get(
                        "start_time"
                    ),

                    "source": data.get(
                        "source",
                        "AGENT"
                    )

                }

                evaluate_event(
                    "PROCESS_OPENED",
                    detection_data
                )

            # ----------------------------------------
            # NOTIFY DASHBOARD
            # ----------------------------------------

            socketio.emit(
                "process_update",
                {

                    "event_id": event_id,

                    "event_type": f"PROCESS_{action}",

                    "pc_name": pc_name,

                    "ip_address": data.get(
                        "ip_address"
                    ),

                    "process_name": process_name,

                    "app_name": app_name,

                    "process_type": data.get(
                        "process_type",
                        "UNKNOWN_PROCESS"
                    ),

                    "pid": data.get("pid"),

                    "parent_pid": data.get(
                        "parent_pid"
                    ),

                    "parent_process": data.get(
                        "parent_process",
                        "Unknown"
                    ),

                    "user": data.get("user"),

                    "path": data.get(
                        "path",
                        ""
                    ),

                    "cmdline": data.get(
                        "cmdline",
                        ""
                    ),

                    "sha256": data.get(
                        "sha256",
                        ""
                    ),

                    "action": action,

                    "timestamp": current_time.isoformat()

                }
            )

            return {

                "success": True,

                "event_id": event_id,

                "message": "Process event stored"

            }

        except DuplicateKeyError:

            existing = process_logs.find_one({
                "event_id": event_id
            }) if event_id else None

            if existing:

                return {

                    "success": True,

                    "event_id": event_id,

                    "message": "Already processed"

                }

            print(
                "[PROCESS ERROR] Duplicate key without matching event"
            )

            return {

                "success": False,

                "event_id": event_id,

                "message": "Duplicate key error"

            }

        except Exception as error:

            print(
                f"[PROCESS ERROR] {error}"
            )

            return {

                "success": False,

                "event_id": event_id,

                "message": "Process event storage failed"

            }

    print(
        "[HANDLER] Enhanced Process handler registered"
    )
