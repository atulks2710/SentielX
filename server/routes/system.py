from flask import Blueprint, jsonify, request

from server.database import get_collection

system_bp = Blueprint(
    "system",
    __name__,
    url_prefix="/api/system"
)


@system_bp.route("/", methods=["GET"])
def get_system_logs():
    try:
        limit = min(
            max(int(request.args.get("limit", 100)), 1),
            500
        )

        system_logs = get_collection("system_logs")

        logs = list(
            system_logs.find({}, {"_id": 0})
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


@system_bp.route("/latest", methods=["GET"])
def get_latest_system_metrics():
    try:
        system_logs = get_collection("system_logs")

        latest_metrics = list(
            system_logs.aggregate([
                {
                    "$sort": {
                        "time": -1
                    }
                },
                {
                    "$group": {
                        "_id": "$pc_name",
                        "latest": {
                            "$first": "$$ROOT"
                        }
                    }
                },
                {
                    "$replaceRoot": {
                        "newRoot": "$latest"
                    }
                },
                {
                    "$project": {
                        "_id": 0
                    }
                },
                {
                    "$sort": {
                        "pc_name": 1
                    }
                }
            ])
        )

        return jsonify({
            "success": True,
            "total_computers": len(latest_metrics),
            "data": latest_metrics
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500