import time
import socket
import threading
import getpass
import platform

import psutil

from datetime import datetime


class SystemMonitor:

    def __init__(self, send_event, interval=30):

        self.send_event = send_event

        self.interval = interval

        self.running = False

        self.thread = None

    def now_str(self):

        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def get_local_ip(self):

        try:

            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

            s.connect(("8.8.8.8", 80))

            ip = s.getsockname()[0]

            s.close()

            return ip

        except Exception:

            return "Unknown"

    def collect_system_info(self):

        try:

            memory = psutil.virtual_memory()

            disk = psutil.disk_usage("C:\\")

            cpu = psutil.cpu_percent(interval=None)

            return {

                "pc_name": socket.gethostname(),

                "ip_address": self.get_local_ip(),

                "user": getpass.getuser(),

                "os": platform.system(),

                "os_version": platform.version(),

                "processor": platform.processor(),

                "cpu_usage": cpu,

                "memory_usage": memory.percent,

                "memory_total_gb": round(
                    memory.total / (1024 ** 3), 2
                ),

                "disk_usage": disk.percent,

                "time": self.now_str()

            }

        except Exception as e:

            print("[SYSTEM MONITOR ERROR]", e)

            return None

    def send_heartbeat(self):

        info = self.collect_system_info()

        if not info:
            return

        print(
            "[HEARTBEAT]",
            info["pc_name"],
            "| CPU:",
            info["cpu_usage"],
            "% | RAM:",
            info["memory_usage"],
            "%"
        )

        # Existing server supports the heartbeat event.
        # Additional system metrics are included in its payload.

        self.send_event("heartbeat", info)

    def start(self):

        if self.running:
            return

        self.running = True

        def monitor():

            print("[SYSTEM MONITOR] Started")

            while self.running:

                try:

                    self.send_heartbeat()

                except Exception as e:

                    print("[SYSTEM MONITOR ERROR]", e)

                time.sleep(self.interval)

        self.thread = threading.Thread(
            target=monitor,
            daemon=True
        )

        self.thread.start()

    def stop(self):

        self.running = False

        if self.thread:

            self.thread.join(timeout=5)

        print("[SYSTEM MONITOR] Stopped")