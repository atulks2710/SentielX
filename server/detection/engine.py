
import os
import re

from datetime import datetime, timezone, timedelta

from server.database import get_collection


def evaluate_event(event_type, event_data):

    event_data = event_data or {}

    alerts = get_collection("alerts")

    event_id = event_data.get("event_id")
    pc_name = event_data.get("pc_name", "Unknown")

    detections = []

    current_time = datetime.now(timezone.utc)

    # ==========================================
    # RULE 1: UNAUTHORIZED USB
    # ==========================================

    if event_type == "USB_INSERTED":

        status = event_data.get("status")

        if status == "UNAUTHORIZED":

            detections.append({
                "alert_type": "UNAUTHORIZED_USB",
                "severity": "HIGH",
                "message": (
                    f"Unauthorized USB detected on {pc_name}: "
                    f"{event_data.get('device_name', 'Unknown')}"
                ),
                "detection_reason": "USB device is not present in the approved device list."
            })

        elif status == "UNKNOWN":

            detections.append({
                "alert_type": "USB_INFORMATION_INCOMPLETE",
                "severity": "MEDIUM",
                "message": (
                    f"USB information incomplete on {pc_name}: "
                    f"{event_data.get('device_name', 'Unknown')}"
                ),
                "detection_reason": "USB identification information is incomplete."
            })

    # ==========================================
    # RULE 2: RAPID FILE DELETION
    # ==========================================

    elif event_type == "FILE_DELETED":

        file_logs = get_collection("file_logs")

        time_window = current_time - timedelta(seconds=60)

        deletion_count = file_logs.count_documents({

            "pc_name": pc_name,

            "event_type": "FILE_DELETED",

            "timestamp": {
                "$gte": time_window
            }

        })

        if deletion_count >= 5:

            detections.append({

                "alert_type": "RAPID_FILE_DELETION",

                "severity": "HIGH",

                "message": (
                    f"Rapid file deletion detected on {pc_name}. "
                    f"{deletion_count} files deleted within 60 seconds."
                ),

                "detection_reason": (
                    "Five or more file deletions occurred within 60 seconds."
                )

            })

    # ==========================================
    # RULE 3: PROCESS DETECTION
    # ==========================================

    elif event_type == "PROCESS_OPENED":

        process_name = os.path.basename(
            event_data.get("process_name", "")
        ).lower()

        cmdline = str(
            event_data.get("cmdline", "")
        ).lower()

        process_path = str(
            event_data.get("path", "")
        ).lower().replace("/", "\\")

        source = event_data.get("source", "")

        # Ignore startup baseline events.
        # These are existing processes detected when
        # the agent initially starts.

        if source != "startup":

            # --------------------------------------
            # RULE 3A: SUSPICIOUS POWERSHELL
            # --------------------------------------

            if process_name in ("powershell.exe", "pwsh.exe"):

                suspicious_patterns = [

                    "-encodedcommand",
                    "frombase64string",
                    "downloadstring",
                    "invoke-expression",
                    "iex ",
                    "-executionpolicy bypass"

                ]

                encoded_command = re.search(
                    r"\s-enc(?:\s|$)",
                    cmdline
                )

                hidden_bypass = (
                    ("-windowstyle hidden" in cmdline
                     or "-w hidden" in cmdline)
                    and (
                        "-nop" in cmdline
                        or "-noprofile" in cmdline
                    )
                    and (
                        "-executionpolicy bypass" in cmdline
                        or "-ep bypass" in cmdline
                    )
                )

                matched_patterns = [
                    pattern for pattern in suspicious_patterns
                    if pattern in cmdline
                ]

                if encoded_command or matched_patterns or hidden_bypass:

                    reason_parts = matched_patterns.copy()

                    if encoded_command:
                        reason_parts.append("encoded PowerShell command")

                    if hidden_bypass:
                        reason_parts.append(
                            "hidden PowerShell execution with policy bypass"
                        )

                    reason = ", ".join(reason_parts)

                    detections.append({

                        "alert_type": "SUSPICIOUS_POWERSHELL",

                        "severity": "HIGH",

                        "message": (
                            f"Suspicious PowerShell execution detected "
                            f"on {pc_name}: {event_data.get('process_name')}"
                        ),

                        "detection_reason": (
                            f"Suspicious PowerShell indicators: {reason}"
                        )

                    })

            # --------------------------------------
            # RULE 3B: SUSPICIOUS SCRIPT EXECUTION
            # --------------------------------------

            script_hosts = (

                "wscript.exe",
                "cscript.exe",
                "mshta.exe",
                "rundll32.exe",
                "regsvr32.exe"

            )

            if process_name in script_hosts:

                suspicious_script_patterns = (

                    "http://",
                    "https://",
                    "javascript:",
                    "vbscript:",
                    "scrobj.dll",
                    "downloadstring",
                    "frombase64string"

                )

                matched_script_patterns = [
                    pattern for pattern in suspicious_script_patterns
                    if pattern in cmdline
                ]

                script_from_temp = (
                    "\\appdata\\local\\temp\\" in cmdline
                    or "\\windows\\temp\\" in cmdline
                )

                if matched_script_patterns or script_from_temp:

                    reasons = matched_script_patterns.copy()

                    if script_from_temp:
                        reasons.append("script referenced from temporary directory")

                    detections.append({

                        "alert_type": "SUSPICIOUS_SCRIPT_EXECUTION",

                        "severity": "HIGH",

                        "message": (
                            f"Suspicious script execution detected on "
                            f"{pc_name}: {event_data.get('process_name')}"
                        ),

                        "detection_reason": (
                            "Suspicious script indicators: "
                            + ", ".join(reasons)
                        )

                    })

            # --------------------------------------
            # RULE 3C: EXECUTABLE FROM TEMP DIRECTORY
            # --------------------------------------

            temporary_locations = (

                "\\appdata\\local\\temp\\",
                "\\windows\\temp\\"

            )

            if (
                process_path.endswith(".exe")
                and any(location in process_path for location in temporary_locations)
            ):

                detections.append({

                    "alert_type": "EXECUTABLE_FROM_TEMP",

                    "severity": "MEDIUM",

                    "message": (
                        f"Executable launched from a temporary directory "
                        f"on {pc_name}: {event_data.get('process_name')}"
                    ),

                    "detection_reason": (
                        f"Executable path is located in a temporary directory: "
                        f"{event_data.get('path', 'Unknown')}"
                    )

                })

            # --------------------------------------
            # RULE 3D: SUSPICIOUS COMMAND EXECUTION
            # --------------------------------------

            suspicious_command = False
            command_reason = ""

            if process_name == "certutil.exe":

                if (
                    "-urlcache" in cmdline
                    or ("-decode" in cmdline and "http" in cmdline)
                ):

                    suspicious_command = True
                    command_reason = (
                        "Certutil used with URL cache or network-based decoding."
                    )

            elif process_name == "bitsadmin.exe":

                if (
                    "/transfer" in cmdline
                    or "/download" in cmdline
                ):

                    suspicious_command = True
                    command_reason = (
                        "BITSAdmin used with transfer or download arguments."
                    )

            elif process_name == "mshta.exe":

                if (
                    "http://" in cmdline
                    or "https://" in cmdline
                    or "javascript:" in cmdline
                    or "vbscript:" in cmdline
                ):

                    suspicious_command = True
                    command_reason = (
                        "MSHTA launched with a URL or script execution argument."
                    )

            elif process_name == "cmd.exe":

                suspicious_tools = (

                    "powershell",
                    "pwsh",
                    "certutil",
                    "bitsadmin",
                    "mshta",
                    "wscript"

                )

                suspicious_download_indicators = (

                    "http://",
                    "https://",
                    "-encodedcommand",
                    "downloadstring",
                    "frombase64string",
                    "-urlcache"

                )

                invokes_suspicious_tool = any(
                    tool in cmdline for tool in suspicious_tools
                )

                contains_suspicious_argument = any(
                    indicator in cmdline
                    for indicator in suspicious_download_indicators
                )

                if (
                    "/c " in cmdline
                    and invokes_suspicious_tool
                    and contains_suspicious_argument
                ):

                    suspicious_command = True

                    command_reason = (
                        "CMD launched another utility with suspicious "
                        "download or encoded-command arguments."
                    )

            if suspicious_command:

                detections.append({

                    "alert_type": "SUSPICIOUS_COMMAND_EXECUTION",

                    "severity": "HIGH",

                    "message": (
                        f"Suspicious command execution detected on "
                        f"{pc_name}: {event_data.get('process_name')}"
                    ),

                    "detection_reason": command_reason

                })

    # ==========================================
    # GENERATE ALERTS
    # ==========================================

    generated_alerts = []

    for detection in detections:

        alert_type = detection["alert_type"]

        # Prevent duplicate alerts for the same event.

        if event_id:

            existing = alerts.find_one({

                "event_id": event_id,
                "alert_type": alert_type

            })

            if existing:
                continue

        # Avoid repeatedly creating the same active
        # alert during one continuous file deletion window.

        if alert_type == "RAPID_FILE_DELETION":

            existing_active_alert = alerts.find_one({

                "pc_name": pc_name,

                "alert_type": alert_type,

                "status": "OPEN",

                "timestamp": {
                    "$gte": current_time - timedelta(seconds=60)
                }

            })

            if existing_active_alert:
                continue

        alert_record = {

            "event_id": event_id,

            "event_type": alert_type,
            "alert_type": alert_type,

            "source": event_type,

            "pc_name": pc_name,

            "severity": detection["severity"],

            "message": detection["message"],

            "detection_reason": detection.get(
                "detection_reason", ""
            ),

            "status": "OPEN",

            "timestamp": current_time,
            "time": current_time

        }

        # Preserve relevant event information.

        for field in (

            "vid",
            "pid",
            "serial",
            "device_name",
            "file_name",
            "file_path",

            "process_name",
            "app_name",
            "user",
            "path",
            "cmdline",
            "source"

        ):

            if field in event_data:
                alert_record[field] = event_data[field]

        alerts.insert_one(alert_record)

        generated_alerts.append(alert_record)

        print(
            f"[DETECTION] {alert_type} | "
            f"Severity: {detection['severity']} | "
            f"PC: {pc_name}"
        )

    return generated_alerts
