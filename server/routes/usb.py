from flask import Blueprint, jsonify, request
from datetime import datetime, timezone
from pymongo.errors import DuplicateKeyError

from server.database import get_collection


usb_bp = Blueprint(
    "usb",
    __name__,
    url_prefix="/api/usb"
)


# ==========================================
# GET USB LOGS
# ==========================================

@usb_bp.route("/", methods=["GET"])
def get_usb_logs():

    try:
        limit = min(
            max(int(request.args.get("limit", 100)), 1),
            500
        )

        filters = {}

        computer = request.args.get("computer")
        status = request.args.get("status")
        event = request.args.get("event")

        if computer:
            filters["pc_name"] = computer

        if status:
            filters["status"] = status.upper()

        if event:
            filters["event"] = event.upper()

        usb_logs = get_collection("usb_logs")

        logs = list(
            usb_logs.find(filters, {"_id": 0})
            .sort("time", -1)
            .limit(limit)
        )

        return jsonify({
            "success": True,
            "count": len(logs),
            "data": logs
        })

    except ValueError:
        return jsonify({
            "success": False,
            "error": "Invalid limit value"
        }), 400

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


# ==========================================
# USB SUMMARY
# ==========================================

@usb_bp.route("/summary", methods=["GET"])
def get_usb_summary():

    try:
        usb_logs = get_collection("usb_logs")

        summary = {
            "total": usb_logs.count_documents({}),

            "authorized": usb_logs.count_documents({
                "status": "AUTHORIZED"
            }),

            "unauthorized": usb_logs.count_documents({
                "status": "UNAUTHORIZED"
            }),

            "unknown": usb_logs.count_documents({
                "status": "UNKNOWN"
            })
        }

        return jsonify({
            "success": True,
            "summary": summary
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


# ==========================================
# APPROVE USB DEVICE
# ==========================================

@usb_bp.route("/approve", methods=["POST"])
def approve_usb():

    try:
        data = request.get_json(silent=True) or {}

        device_name = str(
            data.get("device_name", "Unknown USB")
        ).strip()

        model = str(
            data.get("model", "")
        ).strip()

        vid = str(
            data.get("vid", "")
        ).strip().upper()

        pid = str(
            data.get("pid", "")
        ).strip().upper()

        serial = str(
            data.get("serial", "")
        ).strip()

        approved_by = str(
            data.get("approved_by", "Admin")
        ).strip()

        if not vid or not pid or not serial:

            return jsonify({
                "success": False,
                "error": "VID, PID and serial number are required."
            }), 400

        approved_usb = get_collection("approved_usb")

        device_filter = {
            "vid": vid,
            "pid": pid,
            "serial": serial
        }

        existing = approved_usb.find_one(device_filter)

        if existing:

            if existing.get("revoked") is True:

                return jsonify({
                    "success": False,
                    "error": (
                        "This device was previously revoked. "
                        "Use the restore authorization endpoint "
                        "to authorize it again."
                    )
                }), 409

            return jsonify({
                "success": False,
                "error": "This USB device is already authorized."
            }), 409

        approved_document = {
            "device_name": device_name,
            "model": model,
            "vid": vid,
            "pid": pid,
            "serial": serial,
            "approved_by": approved_by,
            "approved_on": datetime.now(
                timezone.utc
            ).isoformat(),
            "revoked": False,
            "revoked_by": None,
            "revoked_on": None
        }

        approved_usb.insert_one(approved_document)

        return jsonify({
            "success": True,
            "message": "USB device successfully authorized."
        }), 201

    except DuplicateKeyError:

        return jsonify({
            "success": False,
            "error": "This USB device already exists in the whitelist."
        }), 409

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


# ==========================================
# GET AUTHORIZED USB DEVICES
# ==========================================

@usb_bp.route("/approved", methods=["GET"])
def get_approved_usb():

    try:
        approved_usb = get_collection("approved_usb")

        devices = list(
            approved_usb.find(
                {"revoked": {"$ne": True}},
                {"_id": 0}
            ).sort("approved_on", -1)
        )

        return jsonify({
            "success": True,
            "count": len(devices),
            "data": devices
        })

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


# ==========================================
# GET REVOKED USB DEVICES
# ==========================================

@usb_bp.route("/revoked", methods=["GET"])
def get_revoked_usb():

    try:
        approved_usb = get_collection("approved_usb")

        devices = list(
            approved_usb.find(
                {"revoked": True},
                {"_id": 0}
            ).sort("revoked_on", -1)
        )

        return jsonify({
            "success": True,
            "count": len(devices),
            "data": devices
        })

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


# ==========================================
# REVOKE USB AUTHORIZATION
# ==========================================

@usb_bp.route("/revoke", methods=["POST"])
def revoke_usb():

    try:
        data = request.get_json(silent=True) or {}

        vid = str(data.get("vid", "")).strip().upper()
        pid = str(data.get("pid", "")).strip().upper()
        serial = str(data.get("serial", "")).strip()

        revoked_by = str(
            data.get("revoked_by", "Admin")
        ).strip()

        if not vid or not pid or not serial:

            return jsonify({
                "success": False,
                "error": "VID, PID and serial number are required."
            }), 400

        approved_usb = get_collection("approved_usb")

        device_filter = {
            "vid": vid,
            "pid": pid,
            "serial": serial,
            "revoked": {"$ne": True}
        }

        existing = approved_usb.find_one(device_filter)

        if not existing:

            return jsonify({
                "success": False,
                "error": "Authorized USB device not found."
            }), 404

        approved_usb.update_one(
            {"_id": existing["_id"]},
            {
                "$set": {
                    "revoked": True,
                    "revoked_by": revoked_by,
                    "revoked_on": datetime.now(
                        timezone.utc
                    ).isoformat()
                }
            }
        )

        return jsonify({
            "success": True,
            "message": "USB authorization successfully revoked."
        })

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


# ==========================================
# RESTORE REVOKED USB AUTHORIZATION
# ==========================================

@usb_bp.route("/restore", methods=["POST"])
def restore_usb():

    try:
        data = request.get_json(silent=True) or {}

        vid = str(data.get("vid", "")).strip().upper()
        pid = str(data.get("pid", "")).strip().upper()
        serial = str(data.get("serial", "")).strip()

        restored_by = str(
            data.get("restored_by", "Admin")
        ).strip()

        if not vid or not pid or not serial:

            return jsonify({
                "success": False,
                "error": "VID, PID and serial number are required."
            }), 400

        approved_usb = get_collection("approved_usb")

        device = approved_usb.find_one({
            "vid": vid,
            "pid": pid,
            "serial": serial,
            "revoked": True
        })

        if not device:

            return jsonify({
                "success": False,
                "error": "Revoked USB device not found."
            }), 404

        approved_usb.update_one(
            {"_id": device["_id"]},
            {
                "$set": {
                    "revoked": False,
                    "restored_by": restored_by,
                    "restored_on": datetime.now(
                        timezone.utc
                    ).isoformat()
                }
            }
        )

        return jsonify({
            "success": True,
            "message": "USB authorization successfully restored."
        })

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500