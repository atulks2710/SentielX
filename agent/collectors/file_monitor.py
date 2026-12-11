import os
import time
import socket

from datetime import datetime
from threading import Lock, RLock

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class FileMonitorHandler(FileSystemEventHandler):

    def __init__(self, send_event, ignored_paths=None):

        self.send_event = send_event
        self.lock = Lock()
        self.last_events = {}
        self.cooldown = 1

        self.ignored_paths = [
            os.path.normcase(os.path.abspath(path))
            for path in (ignored_paths or [])
        ]

        self.ignored_files = {
            "pending_logs.json",
            "pending_logs.tmp"
        }

        self.ignored_directories = {
            "__pycache__",
            ".git",
            ".venv",
            "venv"
        }

    def now_str(self):
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def get_pc_name(self):
        return socket.gethostname()

    def get_local_ip(self):

        try:
            with socket.socket(
                socket.AF_INET,
                socket.SOCK_DGRAM
            ) as s:

                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]

        except Exception:
            return "Unknown"

    # ==========================================
    # IGNORE INTERNAL FILES
    # ==========================================

    def should_ignore(self, path):

        if not path:
            return True

        normalized_path = os.path.normcase(
            os.path.abspath(path)
        )

        file_name = os.path.basename(
            normalized_path
        ).lower()

        if file_name in self.ignored_files:
            return True

        if (
            file_name.startswith("pending_logs")
            and file_name.endswith((".tmp", ".temp"))
        ):
            return True

        path_parts = normalized_path.split(os.sep)

        if any(
            part.lower() in self.ignored_directories
            for part in path_parts
        ):
            return True

        for ignored_path in self.ignored_paths:

            try:

                if os.path.commonpath(
                    [normalized_path, ignored_path]
                ) == ignored_path:
                    return True

            except ValueError:
                continue

        return False

    # ==========================================
    # PROCESS FILE EVENTS
    # ==========================================

    def process_event(self, event_type, path):

        if not path or self.should_ignore(path):
            return

        if (
            not os.path.isfile(path)
            and event_type != "FILE_DELETED"
        ):
            return

        key = (
            event_type,
            os.path.normcase(path)
        )

        current_time = time.time()

        with self.lock:

            previous_time = self.last_events.get(key, 0)

            if current_time - previous_time < self.cooldown:
                return

            self.last_events[key] = current_time

        data = {

            "pc_name": self.get_pc_name(),
            "ip_address": self.get_local_ip(),

            "event": event_type,

            "file_path": path,
            "file_name": os.path.basename(path),

            "time": self.now_str()

        }

        print("\n============================")
        print("[FILE EVENT]", event_type)
        print("FILE :", data["file_name"])
        print("PATH :", path)
        print("============================")

        self.send_event("file_event", data)

    # ==========================================
    # WATCHDOG EVENTS
    # ==========================================

    def on_created(self, event):

        if not event.is_directory:
            self.process_event(
                "FILE_CREATED",
                event.src_path
            )

    def on_modified(self, event):

        if not event.is_directory:
            self.process_event(
                "FILE_MODIFIED",
                event.src_path
            )

    def on_deleted(self, event):

        if not event.is_directory:
            self.process_event(
                "FILE_DELETED",
                event.src_path
            )

    def on_moved(self, event):

        if event.is_directory:
            return

        self.process_event(
            "FILE_DELETED",
            event.src_path
        )

        self.process_event(
            "FILE_CREATED",
            event.dest_path
        )


# ==============================================
# FILE MONITOR
# ==============================================

class FileMonitor:

    def __init__(self, send_event):

        self.send_event = send_event

        self.observer = None
        self.handler = None

        self.lock = RLock()

        self.running = False

        self.monitored_paths = []

        self.project_root = os.path.dirname(
            os.path.dirname(
                os.path.dirname(
                    os.path.abspath(__file__)
                )
            )
        )

    # ==========================================
    # DEFAULT FOLDERS
    # ==========================================

    def get_default_paths(self):

        home = os.path.expanduser("~")

        folder_names = [
            "Desktop",
            "Documents",
            "Downloads",
            "Pictures",
            "Videos",
            "Music"
        ]

        return [
            os.path.join(home, name)
            for name in folder_names
        ]

    # ==========================================
    # VALIDATE FOLDERS
    # ==========================================

    def validate_paths(self, paths):

        if not isinstance(paths, list):
            raise ValueError("Monitoring paths must be a list")

        validated = []
        seen = set()

        for path in paths:

            if not isinstance(path, str) or not path.strip():
                continue

            absolute_path = os.path.abspath(
                os.path.expanduser(path.strip())
            )

            normalized = os.path.normcase(
                os.path.normpath(absolute_path)
            )

            # Do not monitor the project directory itself
            # or any directory inside it.
            try:

                if os.path.commonpath(
                    [normalized, self.project_root]
                ) == self.project_root:
                    continue

            except ValueError:
                pass

            # Only existing directories can be monitored.
            if not os.path.isdir(absolute_path):
                continue

            if normalized in seen:
                continue

            seen.add(normalized)
            validated.append(absolute_path)

        return validated

    # ==========================================
    # START WATCHDOG OBSERVER
    # ==========================================

    def _start_observer(self, paths):

        handler = FileMonitorHandler(
            self.send_event,
            ignored_paths=[self.project_root]
        )

        observer = Observer()

        scheduled_paths = []

        for path in paths:

            try:

                observer.schedule(
                    handler,
                    path,
                    recursive=True
                )

                scheduled_paths.append(path)

                print(
                    "[FILE MONITOR] Monitoring:",
                    path
                )

            except Exception as error:

                print(
                    f"[FILE MONITOR ERROR] "
                    f"Cannot monitor {path}: {error}"
                )

        if not scheduled_paths:
            raise RuntimeError(
                "No valid monitoring directories available"
            )

        try:
            observer.start()

        except Exception:
            observer.stop()
            raise

        self.observer = observer
        self.handler = handler

        self.monitored_paths = scheduled_paths
        self.running = True

    # ==========================================
    # START MONITORING
    # ==========================================

    def start(self, paths=None):

        with self.lock:

            if self.running:
                return

            if paths is None:
                paths = self.get_default_paths()

            validated_paths = self.validate_paths(paths)

            self._start_observer(validated_paths)

            print("[FILE MONITOR] Started")

            print(
                "[FILE MONITOR] Ignoring SentinelX project:",
                self.project_root
            )

    # ==========================================
    # UPDATE MONITORING PATHS
    # ==========================================

    def update_paths(self, paths):

        validated_paths = self.validate_paths(paths)

        if not validated_paths:
            raise ValueError(
                "No valid monitoring folders supplied"
            )

        with self.lock:

            if (
                self.running
                and set(validated_paths) == set(self.monitored_paths)
            ):
                print(
                    "[FILE MONITOR] No configuration changes"
                )
                return

            print(
                "[FILE MONITOR] Updating monitoring configuration"
            )

            old_observer = self.observer

            if old_observer:

                old_observer.stop()
                old_observer.join(timeout=5)

                if old_observer.is_alive():
                    raise RuntimeError(
                        "Previous file observer did not stop safely"
                    )

            self.observer = None
            self.handler = None
            self.running = False

            self._start_observer(validated_paths)

            print(
                "[FILE MONITOR] Configuration updated successfully"
            )

    # ==========================================
    # GET CURRENT MONITORING PATHS
    # ==========================================

    def get_monitored_paths(self):

        with self.lock:
            return list(self.monitored_paths)

    # ==========================================
    # STOP MONITORING
    # ==========================================

    def stop(self):

        with self.lock:

            if self.observer:

                self.observer.stop()
                self.observer.join(timeout=5)

                if self.observer.is_alive():
                    print(
                        "[FILE MONITOR ERROR] Observer did not stop"
                    )
                    return

            self.observer = None
            self.handler = None

            self.monitored_paths = []

            self.running = False

        print("[FILE MONITOR] Stopped")