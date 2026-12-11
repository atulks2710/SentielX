from flask import Blueprint, jsonify, request

from bson import ObjectId
from bson.errors import InvalidId

import re

from server.database import get_collection


processes_bp = Blueprint(
    "processes",
    __name__,
    url_prefix="/api/processes"
)


# ==========================================
# CONSTANTS
# ==========================================

ALLOWED_CATEGORIES = {
    "USER_APPLICATION",
    "SYSTEM_PROCESS",
    "COMMAND_LINE_TOOL",
    "BACKGROUND_PROCESS",
    "UNKNOWN_PROCESS"
}

ALLOWED_ACTIONS = {
    "OPENED",
    "CLOSED"
}


# ==========================================
# FILTER BUILDER
# ==========================================

def build_process_filters(params):

    filters = {}

    computer = str(params.get("computer") or "").strip()

    if computer:
        filters["pc_name"] = {
            "$regex": re.escape(computer),
            "$options": "i"
        }

    action = str(params.get("action") or "").upper().strip()

    if action:

        if action not in ALLOWED_ACTIONS:
            raise ValueError("Invalid process action.")

        filters["action"] = action

    category = str(params.get("category") or "").upper().strip()

    if category:

        if category not in ALLOWED_CATEGORIES:
            raise ValueError("Invalid process category.")

        filters["process_type"] = category

    search = str(params.get("search") or "").strip()

    if search:

        search_regex = {
            "$regex": re.escape(search),
            "$options": "i"
        }

        search_conditions = [
            {"process_name": search_regex},
            {"app_name": search_regex},
            {"pc_name": search_regex},
            {"user": search_regex},
            {"path": search_regex},
            {"cmdline": search_regex}
        ]

        if search.isdigit():

            search_conditions.append({
                "pid": int(search)
            })

        filters["$or"] = search_conditions

    return filters


# ==========================================
# CONVERT MONGODB DOCUMENTS
# ==========================================

def serialize_process_logs(logs):

    for log in logs:

        log["id"] = str(log.pop("_id"))

    return logs


# ==========================================
# PROCESS LOGS
# ==========================================

@processes_bp.route("/", methods=["GET"], strict_slashes=False)
def get_process_logs():

    try:

        limit = min(
            max(int(request.args.get("limit", 100)), 1),
            500
        )

        filters = build_process_filters(request.args)

        collection = get_collection("process_logs")

        logs = list(
            collection.find(filters)
            .sort([
                ("timestamp", -1),
                ("time", -1)
            ])
            .limit(limit)
        )

        serialize_process_logs(logs)

        return jsonify({

            "success": True,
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


# ==========================================
# PROCESS SUMMARY
# ==========================================

@processes_bp.route("/summary", methods=["GET"], strict_slashes=False)
def get_process_summary():

    try:

        collection = get_collection("process_logs")

        summary = {

            "total": collection.count_documents({}),

            "opened": collection.count_documents({
                "action": "OPENED"
            }),

            "closed": collection.count_documents({
                "action": "CLOSED"
            }),

            "user_applications": collection.count_documents({
                "process_type": "USER_APPLICATION"
            }),

            "system_processes": collection.count_documents({
                "process_type": "SYSTEM_PROCESS"
            }),

            "command_line_tools": collection.count_documents({
                "process_type": "COMMAND_LINE_TOOL"
            }),

            "background_processes": collection.count_documents({
                "process_type": "BACKGROUND_PROCESS"
            }),

            "unknown_processes": collection.count_documents({
                "process_type": "UNKNOWN_PROCESS"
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
# VALIDATE DELETE REQUEST
# ==========================================

def get_deletion_filters(data):

    mode = data.get("mode")

    # --------------------------------------
    # SELECTED RECORDS
    # --------------------------------------

    if mode == "selected":

        ids = data.get("ids", [])

        if not isinstance(ids, list) or not ids:

            raise ValueError(
                "Select at least one process record."
            )

        if len(ids) > 500:

            raise ValueError(
                "Maximum 500 records can be deleted at once."
            )

        try:

            object_ids = []

            for item in ids:

                if not isinstance(item, str):
                    raise ValueError("Invalid record ID.")

                object_ids.append(ObjectId(item))

        except (InvalidId, TypeError):

            raise ValueError(
                "One or more record IDs are invalid."
            )

        return {
            "_id": {
                "$in": object_ids
            }
        }

    # --------------------------------------
    # FILTERED RECORDS
    # --------------------------------------

    elif mode == "filtered":

        filter_data = data.get("filters", {})

        if not isinstance(filter_data, dict):

            raise ValueError("Invalid filters.")

        filters = build_process_filters(filter_data)

        if not filters:

            raise ValueError(
                "Choose at least one filter before deletion."
            )

        return filters

    else:

        raise ValueError("Invalid deletion mode.")


# ==========================================
# DELETE PREVIEW
# ==========================================

@processes_bp.route(
    "/delete/preview",
    methods=["POST"],
    strict_slashes=False
)
def preview_process_deletion():

    try:

        data = request.get_json(silent=True)

        if not isinstance(data, dict):

            return jsonify({

                "success": False,
                "error": "Invalid JSON request."

            }), 400

        filters = get_deletion_filters(data)

        collection = get_collection("process_logs")

        matching_count = collection.count_documents(filters)

        return jsonify({

            "success": True,

            "matching_records": matching_count,

            "message": (
                f"{matching_count} process records match your selection."
            )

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


# ==========================================
# DELETE PROCESS RECORDS
# ==========================================

@processes_bp.route(
    "/delete",
    methods=["POST"],
    strict_slashes=False
)
def delete_process_logs():

    try:

        data = request.get_json(silent=True)

        if not isinstance(data, dict):

            return jsonify({

                "success": False,
                "error": "Invalid JSON request."

            }), 400

        filters = get_deletion_filters(data)

        collection = get_collection("process_logs")

        # ----------------------------------
        # DELETE ONLY PROCESS LOGS
        # ----------------------------------

        result = collection.delete_many(filters)

        return jsonify({

            "success": True,

            "deleted_count": result.deleted_count,

            "message": (
                f"Successfully deleted "
                f"{result.deleted_count} process records."
            )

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