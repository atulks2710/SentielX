from flask import Blueprint, jsonify

from server.database import get_collection

agents_bp = Blueprint(
    "agents",
    __name__,
    url_prefix="/api/agents"
)


@agents_bp.route("/", methods=["GET"])
def get_agents():

    try:
        clients = get_collection("clients")

        agents = list(
            clients.find({}, {"_id": 0})
            .sort("pc_name", 1)
        )

        online = sum(
            1 for agent in agents
            if agent.get("status") == "ONLINE"
        )

        offline = len(agents) - online

        return jsonify({
            "success": True,
            "total": len(agents),
            "online": online,
            "offline": offline,
            "data": agents
        })

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@agents_bp.route("/<pc_name>", methods=["GET"])
def get_agent_details(pc_name):

    try:
        clients = get_collection("clients")

        agent = clients.find_one(
            {"pc_name": pc_name},
            {"_id": 0}
        )

        if not agent:
            return jsonify({
                "success": False,
                "error": "Endpoint not found"
            }), 404

        return jsonify({
            "success": True,
            "data": agent
        })

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500