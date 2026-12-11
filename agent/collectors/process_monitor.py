import time
import threading
import getpass
import socket
import hashlib
import logging

import psutil

from pathlib import Path
from datetime import datetime, timezone


logger = logging.getLogger("SentinelX.ProcessMonitor")


class ProcessMonitor:

    def __init__(self, send_event, interval=2):

        self.send_event = send_event
        self.interval = interval

        self.known_processes = {}

        self.running = False
        self.thread = None

        self.current_user = getpass.getuser().lower()

        # Cache executable hashes to avoid repeatedly
        # reading the same executable every scan.
        self.hash_cache = {}

        self.system_processes = {

            "system",
            "system idle process",
            "svchost.exe",
            "csrss.exe",
            "wininit.exe",
            "services.exe",
            "lsass.exe",
            "smss.exe",
            "winlogon.exe",
            "fontdrvhost.exe",
            "dwm.exe",
            "runtimebroker.exe",
            "dllhost.exe",
            "sihost.exe",
            "textinputhost.exe",
            "backgroundtaskhost.exe",
            "searchhost.exe",
            "startmenuexperiencehost.exe",
            "widgetservice.exe",
            "ctfmon.exe",
            "wmiprvse.exe",
            "conhost.exe"

        }

        self.script_tools = {

            "powershell.exe",
            "pwsh.exe",
            "cmd.exe",
            "wscript.exe",
            "cscript.exe",
            "python.exe",
            "pythonw.exe",
            "node.exe",
            "java.exe",
            "mshta.exe"

        }

        self.friendly_names = {

            "chrome.exe": "Google Chrome",
            "msedge.exe": "Microsoft Edge",
            "firefox.exe": "Mozilla Firefox",
            "code.exe": "Visual Studio Code",
            "notepad.exe": "Notepad",
            "calc.exe": "Calculator",
            "snippingtool.exe": "Snipping Tool",
            "whatsapp.root.exe": "WhatsApp",
            "whatsapp.exe": "WhatsApp",
            "winword.exe": "Microsoft Word",
            "excel.exe": "Microsoft Excel",
            "powerpnt.exe": "Microsoft PowerPoint",
            "acrobat.exe": "Adobe Acrobat",
            "powershell.exe": "Windows PowerShell",
            "pwsh.exe": "PowerShell",
            "cmd.exe": "Command Prompt",
            "mongodbcompass.exe": "MongoDB Compass",
            "explorer.exe": "Windows Explorer",
            "spotify.exe": "Spotify",
            "teams.exe": "Microsoft Teams",
            "discord.exe": "Discord"

        }

    # ==========================================
    # TIME AND SYSTEM INFORMATION
    # ==========================================

    def now_str(self):

        return datetime.now(timezone.utc).isoformat()

    def get_pc_name(self):

        return socket.gethostname()

    def get_local_ip(self):

        try:

            s = socket.socket(
                socket.AF_INET,
                socket.SOCK_DGRAM
            )

            s.connect(("8.8.8.8", 80))

            ip = s.getsockname()[0]

            s.close()

            return ip

        except Exception:

            return "Unknown"

    # ==========================================
    # APPLICATION NAME
    # ==========================================

    def friendly_app_name(self, process_name, exe_path):

        name = (process_name or "").lower()

        if name in self.friendly_names:

            return self.friendly_names[name]

        if exe_path:

            return Path(exe_path).stem

        return process_name or "Unknown"

    # ==========================================
    # PROCESS CLASSIFICATION
    # ==========================================

    def classify_process(self, process_name, exe_path):

        name = (process_name or "").lower()

        path = (
            exe_path or ""
        ).lower().replace("/", "\\")

        if name in self.system_processes:

            return "SYSTEM_PROCESS"

        if name in self.script_tools:

            return "COMMAND_LINE_TOOL"

        if (
            "\\windows\\system32\\" in path
            or "\\windows\\syswow64\\" in path
        ):

            return "SYSTEM_PROCESS"

        if (
            "\\appdata\\" in path
            or "\\program files\\" in path
            or "\\program files (x86)\\" in path
        ):

            return "USER_APPLICATION"

        if "\\windows\\" in path:

            return "SYSTEM_PROCESS"

        if not exe_path:

            return "UNKNOWN_PROCESS"

        return "BACKGROUND_PROCESS"

    # ==========================================
    # SHA256 FILE HASH
    # ==========================================

    def calculate_sha256(self, exe_path):

        if not exe_path:

            return ""

        try:

            path = Path(exe_path)

            if not path.is_file():

                return ""

            stat = path.stat()

            cache_key = str(path).lower()

            cached = self.hash_cache.get(cache_key)

            # Reuse cached hash if file has not changed.

            if cached:

                if (
                    cached["mtime"] == stat.st_mtime
                    and cached["size"] == stat.st_size
                ):

                    return cached["sha256"]

            sha256 = hashlib.sha256()

            with path.open("rb") as file:

                for chunk in iter(
                    lambda: file.read(1024 * 1024),
                    b""
                ):

                    sha256.update(chunk)

            file_hash = sha256.hexdigest()

            self.hash_cache[cache_key] = {

                "mtime": stat.st_mtime,
                "size": stat.st_size,
                "sha256": file_hash

            }

            return file_hash

        except (
            PermissionError,
            OSError
        ):

            return ""

    # ==========================================
    # PROCESS INFORMATION
    # ==========================================

    def get_process_information(self, proc):

        try:

            # proc.info is populated because scan_current_processes()
            # uses psutil.process_iter() with requested attributes.

            info = proc.info

            pid = info.get("pid")

            process_name = (
                info.get("name") or "Unknown"
            )

            exe_path = (
                info.get("exe") or ""
            )

            username = (
                info.get("username") or "Unknown"
            )

            cmdline = info.get("cmdline") or []

            # Parent process information

            parent_pid = None
            parent_name = "Unknown"

            try:

                parent = proc.parent()

                if parent:

                    parent_pid = parent.pid

                    parent_name = parent.name()

            except (
                psutil.NoSuchProcess,
                psutil.AccessDenied
            ):

                pass

            # Process start time

            try:

                create_time = proc.create_time()

                start_time = datetime.fromtimestamp(
                    create_time,
                    timezone.utc
                ).isoformat()

            except (
                psutil.NoSuchProcess,
                psutil.AccessDenied,
                OSError
            ):

                start_time = None

            # Classification

            process_type = self.classify_process(
                process_name,
                exe_path
            )

            # Executable hash

            file_hash = self.calculate_sha256(
                exe_path
            )

            return {

                "pid": pid,

                "process_name": process_name,

                "app_name": self.friendly_app_name(
                    process_name,
                    exe_path
                ),

                "process_type": process_type,

                "exe_path": exe_path,

                "cmdline": " ".join(
                    str(arg) for arg in cmdline
                ),

                "user": username,

                "parent_pid": parent_pid,

                "parent_process": parent_name,

                "start_time": start_time,

                "sha256": file_hash

            }

        except (
            psutil.NoSuchProcess,
            psutil.AccessDenied,
            psutil.ZombieProcess
        ):

            return None

    # ==========================================
    # SCAN ALL ACCESSIBLE PROCESSES
    # ==========================================

    def scan_current_processes(self):

        processes = {}

        # IMPORTANT:
        # Request attributes here so proc.info is available.

        for proc in psutil.process_iter(
            [
                "pid",
                "name",
                "exe",
                "username",
                "cmdline"
            ]
        ):

            try:

                info = self.get_process_information(proc)

                if not info:

                    continue

                pid = info["pid"]

                processes[pid] = info

            except (
                psutil.NoSuchProcess,
                psutil.AccessDenied,
                psutil.ZombieProcess
            ):

                continue

            except Exception:

                logger.exception(
                    "Error collecting process information"
                )

        return processes

    # ==========================================
    # SEND PROCESS EVENT
    # ==========================================

    def emit_process_event(
        self,
        action,
        info,
        source="live"
    ):

        data = {

            "pc_name": self.get_pc_name(),

            "ip_address": self.get_local_ip(),

            "app_name": info.get(
                "app_name",
                "Unknown"
            ),

            "process_name": info.get(
                "process_name",
                "Unknown"
            ),

            "process_type": info.get(
                "process_type",
                "UNKNOWN_PROCESS"
            ),

            "pid": info.get("pid"),

            "parent_pid": info.get(
                "parent_pid"
            ),

            "parent_process": info.get(
                "parent_process",
                "Unknown"
            ),

            "user": info.get(
                "user",
                "Unknown"
            ),

            "path": info.get(
                "exe_path",
                ""
            ),

            "cmdline": info.get(
                "cmdline",
                ""
            ),

            "sha256": info.get(
                "sha256",
                ""
            ),

            "start_time": info.get(
                "start_time"
            ),

            "action": action,

            "event": "PROCESS_" + action,

            "time": self.now_str(),

            "source": source

        }

        logger.info(
            "%s | %s | PID: %s | TYPE: %s",
            action,
            data["process_name"],
            data["pid"],
            data["process_type"]
        )

        try:

            self.send_event(
                "process_event",
                data
            )

        except Exception:

            logger.exception(
                "Failed to send process event"
            )

    # ==========================================
    # INITIAL PROCESS BASELINE
    # ==========================================

    def initialize_baseline(self):

        self.known_processes = (
            self.scan_current_processes()
        )

        logger.info(
            "Initial processes discovered: %s",
            len(self.known_processes)
        )

        # Report processes already running at startup.

        for pid, info in self.known_processes.items():

            self.emit_process_event(
                "OPENED",
                info,
                source="startup"
            )

    # ==========================================
    # PROCESS CHANGE DETECTION
    # ==========================================

    def scan(self):

        current_processes = (
            self.scan_current_processes()
        )

        # Newly started processes

        for pid, info in current_processes.items():

            if pid not in self.known_processes:

                self.emit_process_event(
                    "OPENED",
                    info,
                    source="live"
                )

        # Terminated processes

        for pid, info in list(
            self.known_processes.items()
        ):

            if pid not in current_processes:

                self.emit_process_event(
                    "CLOSED",
                    info,
                    source="live"
                )

        self.known_processes = current_processes

    # ==========================================
    # START MONITOR
    # ==========================================

    def start(self):

        if self.running:

            return

        self.running = True

        def monitor():

            logger.info(
                "Enhanced Process Monitor started"
            )

            try:

                self.initialize_baseline()

            except Exception:

                logger.exception(
                    "Process baseline initialization failed"
                )

            while self.running:

                try:

                    self.scan()

                except Exception:

                    logger.exception(
                        "Process monitoring error"
                    )

                time.sleep(self.interval)

        self.thread = threading.Thread(
            target=monitor,
            daemon=True
        )

        self.thread.start()

    # ==========================================
    # STOP MONITOR
    # ==========================================

    def stop(self):

        self.running = False

        if self.thread:

            self.thread.join(timeout=5)

        logger.info(
            "Process Monitor stopped"
        )