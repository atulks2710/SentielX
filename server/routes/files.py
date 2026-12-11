from flask import Blueprint, jsonify, request
from server.database import get_collection

files_bp = Blueprint(
    "files",
    __name__,
    url_prefix="/api/files"
)


@files_bp.route("/", methods=["GET"])
def get_file_logs():
    try:
        limit = min(max(int(request.args.get("limit", 100)), 1), 500)

        filters = {}

        computer = request.args.get("computer")
        event = request.args.get("event")

        if computer:
            filters["pc_name"] = computer

        if event:
            filters["event"] = event.upper()

        collection = get_collection("file_logs")

        logs = list(
            collection.find(filters, {"_id": 0})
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


@files_bp.route("/summary", methods=["GET"])
def get_file_summary():
    try:
        collection = get_collection("file_logs")

        summary = {
            "total": collection.count_documents({}),
            "created": collection.count_documents({
                "event": "FILE_CREATED"
            }),
            "modified": collection.count_documents({
                "event": "FILE_MODIFIED"
            }),
            "deleted": collection.count_documents({
                "event": "FILE_DELETED"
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