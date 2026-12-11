from flask import Blueprint, jsonify

from server.database import get_collection

dashboard_bp = Blueprint(
    "dashboard",
    __name__,
    url_prefix="/api/dashboard"
)


@dashboard_bp.route("/", methods=["GET"])
def get_dashboard():

    try:
        clients = get_collection("clients")
        usb_logs = get_collection("usb_logs")
        file_logs = get_collection("file_logs")
        process_logs = get_collection("process_logs")
        system_logs = get_collection("system_logs")
        alerts = get_collection("alerts")

        # Endpoint statistics
        total_endpoints = clients.count_documents({})
        online_endpoints = clients.count_documents(
            {"status": "ONLINE"}
        )
        offline_endpoints = total_endpoints - online_endpoints

        # Security alert statistics
        total_alerts = alerts.count_documents({})
        high_alerts = alerts.count_documents(
            {"severity": "HIGH"}
        )
        medium_alerts = alerts.count_documents(
            {"severity": "MEDIUM"}
        )

        # Event statistics
        total_usb_events = usb_logs.count_documents({})
        total_file_events = file_logs.count_documents({})
        total_process_events = process_logs.count_documents({})

        # Latest system metrics
        latest_system = list(
            system_logs.aggregate([
                {"$sort": {"time": -1}},
                {
                    "$group": {
                        "_id": "$pc_name",
                        "latest": {"$first": "$$ROOT"}
                    }
                },
                {"$replaceRoot": {"newRoot": "$latest"}},
                {"$project": {"_id": 0}}
            ])
        )

        # Recent events
        recent_usb = list(
            usb_logs.find({}, {"_id": 0})
            .sort("time", -1)
            .limit(5)
        )

        recent_files = list(
            file_logs.find({}, {"_id": 0})
            .sort("time", -1)
            .limit(5)
        )

        recent_processes = list(
            process_logs.find({}, {"_id": 0})
            .sort("time", -1)
            .limit(5)
        )

        recent_alerts = list(
            alerts.find({}, {"_id": 0})
            .sort("time", -1)
            .limit(5)
        )

        return jsonify({
            "success": True,

            "endpoints": {
                "total": total_endpoints,
                "online": online_endpoints,
                "offline": offline_endpoints
            },

            "alerts": {
                "total": total_alerts,
                "high": high_alerts,
                "medium": medium_alerts
            },

            "events": {
                "usb": total_usb_events,
                "files": total_file_events,
                "processes": total_process_events
            },

            "system_metrics": latest_system,

            "recent_activity": {
                "usb": recent_usb,
                "files": recent_files,
                "processes": recent_processes,
                "alerts": recent_alerts
            }
        })

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500