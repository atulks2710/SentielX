from flask import Blueprint, jsonify, request
from datetime import datetime, timezone

from server.database import get_collection

logs_bp = Blueprint("logs", __name__, url_prefix="/api/logs")


LOG_COLLECTIONS = {
    "usb": "usb_logs",
    "files": "file_logs",
    "processes": "process_logs",
    "system": "system_logs",
    "alerts": "alerts"
}


def build_log_filter():
    filters = {}

    computer = request.args.get("computer")
    event_type = request.args.get("event_type")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    if computer:
        filters["pc_name"] = computer

    if event_type:
        filters["event"] = event_type.upper()

    time_filter = {}

    try:
        if start_date:
            time_filter["$gte"] = datetime.fromisoformat(
                start_date.replace("Z", "+00:00")
            )

        if end_date:
            time_filter["$lte"] = datetime.fromisoformat(
                end_date.replace("Z", "+00:00")
            )

    except ValueError:
        raise ValueError("Invalid date format. Use ISO format.")

    if time_filter:
        filters["time"] = time_filter

    return filters


@logs_bp.route("/", methods=["GET"])
def get_all_logs():
    try:
        limit = min(max(int(request.args.get("limit", 100)), 1), 500)
        filters = build_log_filter()

        result = {}

        for category, collection_name in LOG_COLLECTIONS.items():
            collection = get_collection(collection_name)

            result[category] = list(
                collection.find(filters, {"_id": 0})
                .sort("time", -1)
                .limit(limit)
            )

        return jsonify({
            "success": True,
            "data": result
        })

    except ValueError as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@logs_bp.route("/<category>", methods=["GET"])
def get_category_logs(category):

    if category not in LOG_COLLECTIONS:
        return jsonify({
            "success": False,
            "error": "Invalid log category"
        }), 400

    try:
        limit = min(max(int(request.args.get("limit", 100)), 1), 500)
        filters = build_log_filter()

        collection = get_collection(LOG_COLLECTIONS[category])

        logs = list(
            collection.find(filters, {"_id": 0})
            .sort("time", -1)
            .limit(limit)
        )

        return jsonify({
            "success": True,
            "category": category,
            "count": len(logs),
            "data": logs
        })

    except ValueError as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500