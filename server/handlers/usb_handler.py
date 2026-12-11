from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from server.database import get_collection
from server.detection.engine import evaluate_event


def register_usb_handler(socketio):

    usb_logs = get_collection("usb_logs")
    approved_usb = get_collection("approved_usb")

    @socketio.on("usb_inserted")
    def handle_usb_inserted(data):

        data = data or {}
        event_id = data.get("event_id")

        try:

            # ========================================
            # DUPLICATE EVENT PROTECTION
            # ========================================

            if event_id:

                existing = usb_logs.find_one({
                    "event_id": event_id
                })

                if existing:

                    return {
                        "success": True,
                        "event_id": event_id,
                        "message": "Already processed"
                    }

            # ========================================
            # EXTRACT USB INFORMATION
            # ========================================

            pc_name = data.get("pc_name", "Unknown")
            device_name = data.get("device_name", "Unknown")

            vid = str(data.get("vid") or "").strip().upper()
            pid = str(data.get("pid") or "").strip().upper()
            serial = str(data.get("serial") or "").strip()

            current_time = datetime.now(timezone.utc)

            # ========================================
            # USB AUTHORIZATION CHECK
            # ========================================

            approved_device = None

            if not vid or not pid or not serial:

                status = "UNKNOWN"

            else:

                approved_device = approved_usb.find_one({

                    "vid": vid,
                    "pid": pid,
                    "serial": serial,

                    # Revoked devices must not match.
                    "revoked": {
                        "$ne": True
                    }

                })

                if approved_device:

                    status = "AUTHORIZED"

                else:

                    status = "UNAUTHORIZED"

            # ========================================
            # STANDARDIZED USB LOG
            # ========================================

            usb_record = {

                "event_id": event_id,

                "event_type": "USB_INSERTED",
                "event": "USB_INSERTED",

                "source": "usb_monitor",

                "pc_name": pc_name,
                "ip_address": data.get("ip_address"),

                "device_name": device_name,
                "model": data.get("model"),

                "vid": vid or None,
                "pid": pid or None,
                "serial": serial or None,

                "status": status,

                "timestamp": current_time,
                "time": current_time

            }

            usb_logs.insert_one(usb_record)

            # ========================================
            # SERVER CONSOLE
            # ========================================

            print(
                f"[USB] {device_name} | "
                f"PC: {pc_name} | "
                f"VID: {vid or 'Unknown'} | "
                f"PID: {pid or 'Unknown'} | "
                f"SERIAL: {serial or 'Unknown'} | "
                f"Status: {status}"
            )

            # ========================================
            # SECURITY DETECTION ENGINE
            # ========================================

            detection_data = {

                "event_id": event_id,

                "pc_name": pc_name,
                "ip_address": data.get("ip_address"),

                "device_name": device_name,
                "model": data.get("model"),

                "vid": vid or None,
                "pid": pid or None,
                "serial": serial or None,

                "status": status

            }

            # The detection engine should generate an
            # unauthorized USB alert only for UNAUTHORIZED.
            # AUTHORIZED devices are normal activity.

            evaluate_event(
                event_type="USB_INSERTED",
                event_data=detection_data
            )

            # ========================================
            # DASHBOARD REAL-TIME UPDATE
            # ========================================

            socketio.emit(
                "usb_update",
                {

                    "event_id": event_id,

                    "event_type": "USB_INSERTED",

                    "pc_name": pc_name,
                    "device_name": device_name,

                    "vid": vid or None,
                    "pid": pid or None,
                    "serial": serial or None,

                    "status": status,

                    "timestamp": current_time.isoformat()

                }
            )

            return {

                "success": True,
                "event_id": event_id,
                "status": status,
                "message": "USB event stored"

            }

        except DuplicateKeyError:

            existing = usb_logs.find_one({

                "event_id": event_id

            }) if event_id else None

            if existing:

                return {

                    "success": True,
                    "event_id": event_id,
                    "message": "Already processed"

                }

            print(
                "[USB ERROR] Duplicate key without matching event"
            )

            return {

                "success": False,
                "event_id": event_id,
                "message": "Duplicate key error"

            }

        except Exception as error:

            print(f"[USB ERROR] {error}")

            return {

                "success": False,
                "event_id": event_id,
                "message": "USB event processing failed"

            }

    print("[HANDLER] USB handler registered")