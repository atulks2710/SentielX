from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from server.database import get_collection
from server.detection.engine import evaluate_event


def register_file_handler(socketio):

    file_logs = get_collection("file_logs")

    ALLOWED_EVENTS = {
        "FILE_CREATED",
        "FILE_MODIFIED",
        "FILE_DELETED"
    }

    @socketio.on("file_event")
    def handle_file_event(data):

        data = data or {}
        event_id = data.get("event_id")

        try:

            # ----------------------------------------
            # Duplicate Event Protection
            # ----------------------------------------

            if event_id:

                existing = file_logs.find_one({
                    "event_id": event_id
                })

                if existing:

                    return {
                        "success": True,
                        "event_id": event_id,
                        "message": "Already processed"
                    }

            # ----------------------------------------
            # Extract Event Information
            # ----------------------------------------

            pc_name = data.get("pc_name", "Unknown")

            event = data.get("event") or data.get("event_type")

            if event not in ALLOWED_EVENTS:

                print(
                    f"[FILE] Invalid event received: {event}"
                )

                return {
                    "success": False,
                    "event_id": event_id,
                    "message": "Invalid file event"
                }

            file_name = data.get("file_name")
            file_path = data.get("file_path")

            current_time = datetime.now(timezone.utc)

            # ----------------------------------------
            # Standardized File Log Record
            # ----------------------------------------

            file_record = {

                "event_id": event_id,

                "event_type": event,
                "event": event,

                "source": "file_monitor",

                "pc_name": pc_name,
                "ip_address": data.get("ip_address"),

                "file_name": file_name,
                "file_path": file_path,

                "timestamp": current_time,
                "time": current_time
            }

            file_logs.insert_one(file_record)

            print(
                f"[FILE] {event} | "
                f"PC: {pc_name} | "
                f"File: {file_name}"
            )

            # ----------------------------------------
            # CENTRALIZED SECURITY DETECTION
            # ----------------------------------------

            evaluate_event(
                event_type=event,
                event_data={
                    "event_id": event_id,
                    "pc_name": pc_name,
                    "ip_address": data.get("ip_address"),
                    "file_name": file_name,
                    "file_path": file_path
                }
            )

            # ----------------------------------------
            # Notify Dashboard
            # ----------------------------------------

            socketio.emit(
                "file_update",
                {
                    "event_id": event_id,
                    "event_type": event,
                    "pc_name": pc_name,
                    "file_name": file_name,
                    "file_path": file_path,
                    "event": event,
                    "timestamp": current_time.isoformat()
                }
            )

            return {
                "success": True,
                "event_id": event_id,
                "message": "File event stored"
            }

        except DuplicateKeyError:

            existing = file_logs.find_one({
                "event_id": event_id
            }) if event_id else None

            if existing:

                return {
                    "success": True,
                    "event_id": event_id,
                    "message": "Already processed"
                }

            print(
                "[FILE ERROR] Duplicate key without matching event"
            )

            return {
                "success": False,
                "event_id": event_id,
                "message": "Duplicate key error"
            }

        except Exception as error:

            print(f"[FILE ERROR] {error}")

            return {
                "success": False,
                "event_id": event_id,
                "message": "File event processing failed"
            }

    print("[HANDLER] File handler registered")