from flask import Blueprint, jsonify, request

from server.database import get_collection

alerts_bp = Blueprint(
    "alerts",
    __name__,
    url_prefix="/api/alerts"
)


@alerts_bp.route("/", methods=["GET"])
def get_alerts():
    try:
        limit = min(
            max(int(request.args.get("limit", 100)), 1),
            500
        )

        alerts_collection = get_collection("alerts")

        alerts = list(
            alerts_collection.find({}, {"_id": 0})
            .sort("time", -1)
            .limit(limit)
        )

        return jsonify({
            "success": True,
            "total_alerts": len(alerts),
            "data": alerts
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


@alerts_bp.route("/summary", methods=["GET"])
def get_alert_summary():
    try:
        alerts_collection = get_collection("alerts")

        summary = {
            "total": alerts_collection.count_documents({}),
            "critical": alerts_collection.count_documents(
                {"severity": "CRITICAL"}
            ),
            "high": alerts_collection.count_documents(
                {"severity": "HIGH"}
            ),
            "medium": alerts_collection.count_documents(
                {"severity": "MEDIUM"}
            ),
            "low": alerts_collection.count_documents(
                {"severity": "LOW"}
            )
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