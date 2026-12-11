import os
import time
import logging
import threading

from .config import (
    USB_SCAN_INTERVAL,
    PROCESS_SCAN_INTERVAL,
    SYSTEM_SCAN_INTERVAL,
    RECONNECT_INTERVAL,
    get_pc_name,
    get_local_ip
)

from .communication import AgentCommunication
from .response.lockdown_manager import LockdownManager


from .collectors import (
    USBMonitor,
    FileMonitor,
    ProcessMonitor,
    SystemMonitor
)


# ==========================================
# LOGGING CONFIGURATION
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    )
)

logger = logging.getLogger("SentinelX.Agent")


class SentinelXAgent:

    def __init__(self):

        self.communication = AgentCommunication()

        # Initialize the local endpoint lockdown manager.
        self.lockdown_manager = LockdownManager()

        # Register the callback for server response commands.
        self.communication.set_response_command_callback(
            self.handle_response_command
        )

        
        self.running = False
        self.stop_event = threading.Event()

        self.file_monitor_enabled = True
        self.file_monitor_paths = []

        self.monitoring_lock = threading.RLock()

        # ==================================
        # INITIALIZE COLLECTORS
        # ==================================

        self.usb_monitor = USBMonitor(
            self.communication.send_event,
            interval=USB_SCAN_INTERVAL
        )

        self.file_monitor = FileMonitor(
            self.communication.send_event
        )

        self.process_monitor = ProcessMonitor(
            self.communication.send_event,
            interval=PROCESS_SCAN_INTERVAL
        )

        self.system_monitor = SystemMonitor(
            self.communication.send_event,
            interval=SYSTEM_SCAN_INTERVAL
        )

        self.collectors = [
            ("USB Monitor", self.usb_monitor),
            ("File Monitor", self.file_monitor),
            ("Process Monitor", self.process_monitor),
            ("System Monitor", self.system_monitor)
        ]

        # Register live configuration callback
        self.communication.set_monitoring_config_callback(
            self.apply_monitoring_config
        )

    # ======================================
    # REPORT ACTUAL MONITORING STATUS
    # ======================================

    def report_monitoring_status(self):

        if not self.communication.connected:
            logger.warning(
                "Cannot report monitoring status: server disconnected"
            )
            return False

        folders = []

        if self.file_monitor_enabled:

            for path in self.file_monitor_paths:

                folders.append({
                    "name": os.path.basename(
                        os.path.normpath(path)
                    ) or path,
                    "path": path
                })

        payload = {
            "enabled": self.file_monitor_enabled,
            "folders": folders
        }

        try:

            response = self.communication.sio.call(
                "monitoring_status",
                payload,
                timeout=10
            )

            if isinstance(response, dict) and response.get("success"):

                logger.info(
                    "Monitoring status reported successfully. "
                    "Active folders: %s",
                    response.get("active_folder_count", 0)
                )

                return True

            logger.warning(
                "Server rejected monitoring status: %s",
                response
            )

            return False

        except Exception:

            logger.exception(
                "Failed to report monitoring status"
            )

            return False

    # ======================================
    # LOAD INITIAL MONITORING CONFIGURATION
    # ======================================

    def configure_file_monitor(self):

        logger.info(
            "Loading file monitoring configuration..."
        )

        monitoring = None

        if self.communication.connected:

            monitoring = (
                self.communication.request_monitoring_config()
            )

        if not isinstance(monitoring, dict):

            logger.warning(
                "No server monitoring configuration available. "
                "Using local default folders."
            )

            self.apply_monitoring_config({
                "enabled": True,
                "folders": []
            })

            return

        self.apply_monitoring_config(monitoring)

    # ======================================
    # APPLY MONITORING CONFIGURATION
    # ======================================

    def apply_monitoring_config(self, monitoring):

        if not isinstance(monitoring, dict):

            logger.error(
                "Invalid monitoring configuration received"
            )

            return False

        with self.monitoring_lock:

            enabled = monitoring.get("enabled", True)

            if not isinstance(enabled, bool):

                logger.error(
                    "Invalid global monitoring status"
                )

                return False

            # ----------------------------------
            # GLOBAL MONITORING DISABLED
            # ----------------------------------

            if not enabled:

                logger.warning(
                    "File monitoring disabled by server"
                )

                try:

                    self.file_monitor.stop()

                    self.file_monitor_enabled = False
                    self.file_monitor_paths = []

                    logger.info(
                        "File Monitor stopped successfully"
                    )

                    self.report_monitoring_status()

                    return True

                except Exception:

                    logger.exception(
                        "Unable to stop File Monitor"
                    )

                    return False

            # ----------------------------------
            # READ CONFIGURED FOLDERS
            # ----------------------------------

            folders = monitoring.get("folders", [])

            if not isinstance(folders, list):

                logger.error(
                    "Invalid folder configuration received"
                )

                return False

            configured_paths = []

            # Empty configuration means local defaults
            if not folders:

                configured_paths = (
                    self.file_monitor.get_default_paths()
                )

                logger.info(
                    "Using six default monitoring folders"
                )

            else:

                for folder in folders:

                    if not isinstance(folder, dict):
                        continue

                    if folder.get("enabled") is not True:
                        continue

                    path = folder.get("path")

                    if (
                        not isinstance(path, str)
                        or not path.strip()
                    ):
                        continue

                    configured_paths.append(path)

            # ----------------------------------
            # VALIDATE PATHS
            # ----------------------------------

            try:

                validated_paths = (
                    self.file_monitor.validate_paths(
                        configured_paths
                    )
                )

            except Exception:

                logger.exception(
                    "Folder validation failed"
                )

                return False

            if not validated_paths:

                logger.warning(
                    "No valid folders available. "
                    "Existing monitoring configuration preserved."
                )

                return False

            # ----------------------------------
            # START OR UPDATE FILE MONITOR
            # ----------------------------------

            try:

                if self.file_monitor.running:

                    self.file_monitor.update_paths(
                        validated_paths
                    )

                else:

                    self.file_monitor.start(
                        paths=validated_paths
                    )

                self.file_monitor_enabled = True

                self.file_monitor_paths = (
                    self.file_monitor.get_monitored_paths()
                )

                logger.info(
                    "File monitoring configuration applied successfully"
                )

                logger.info(
                    "Active monitored folders: %s",
                    len(self.file_monitor_paths)
                )

                for path in self.file_monitor_paths:

                    logger.info(
                        "Monitoring folder: %s",
                        path
                    )

                # Report actual folders to server
                self.report_monitoring_status()

                return True

            except Exception:

                logger.exception(
                    "Failed to apply file monitoring configuration"
                )

                return False

    # ==========================================
    # ENDPOINT RESPONSE COMMAND HANDLER
    # ==========================================

    def handle_response_command(self, data):

        if not isinstance(data, dict):
            logger.warning("Invalid response command received")
            return False

        command = str(data.get("command", "")).upper().strip()

        logger.info("Response command received: %s", command)

        if command == "LOCK":

            result = self.lockdown_manager.start_lockdown()

            if result:
                logger.warning("Endpoint lockdown screen started")
                return True

            logger.error(
                "Lockdown could not start. Check local credentials "
                "and the agent log."
            )
            return False

        if command == "UNLOCK":

            # Remote unlock remains intentionally disabled until
            # administrator authentication and command verification
            # are implemented on both server and agent.
            logger.warning(
                "Remote unlock is disabled. Use the local password "
                "or emergency recovery code."
            )
            return False

        logger.warning("Unsupported response command: %s", command)
        return False

    # ======================================
    # START COLLECTORS
    # ======================================

    def start_collectors(self):

        started = []

        for name, collector in self.collectors:

            try:

                if collector is self.file_monitor:

                    if not self.file_monitor_enabled:

                        logger.info(
                            "File Monitor skipped: disabled by server"
                        )

                        continue

                    if not self.file_monitor_paths:

                        logger.warning(
                            "File Monitor skipped: no enabled folders"
                        )

                        continue

                    if not collector.running:

                        collector.start(
                            paths=self.file_monitor_paths
                        )

                else:

                    collector.start()

                started.append(collector)

                logger.info(
                    "%s started successfully",
                    name
                )

            except Exception:

                logger.exception(
                    "Failed to start %s",
                    name
                )

                for running_collector in reversed(started):

                    try:

                        running_collector.stop()

                    except Exception:

                        logger.exception(
                            "Collector rollback failed"
                        )

                raise

    # ======================================
    # STOP COLLECTORS
    # ======================================

    def stop_collectors(self):

        for name, collector in reversed(self.collectors):

            try:

                collector.stop()

                logger.info(
                    "%s stopped",
                    name
                )

            except Exception:

                logger.exception(
                    "Error stopping %s",
                    name
                )

    # ======================================
    # AGENT START
    # ======================================

    def start(self):

        if self.running:
            return

        logger.info("================================")
        logger.info("       SENTINELX AGENT")
        logger.info("================================")

        logger.info(
            "PC Name: %s",
            get_pc_name()
        )

        logger.info(
            "IP Address: %s",
            get_local_ip()
        )

        # Connect to server
        self.communication.connect()

        # Load initial monitoring configuration
        self.configure_file_monitor()

        # Start all collectors
        self.start_collectors()

        self.running = True

        # Report once more after collectors start
        self.report_monitoring_status()

        logger.info(
            "All monitoring collectors are running"
        )

    # ======================================
    # MAIN LOOP
    # ======================================

    def run(self):

        self.start()

        try:

            while not self.stop_event.is_set():

                try:

                    if not self.communication.connected:

                        self.communication.ensure_connected()

                    if self.communication.connected:

                        self.communication.flush_queue()

                    self.stop_event.wait(
                        RECONNECT_INTERVAL
                    )

                except Exception:

                    logger.exception(
                        "Agent main loop error"
                    )

                    self.stop_event.wait(2)

        except KeyboardInterrupt:

            logger.info(
                "Keyboard interrupt received"
            )

        finally:

            self.shutdown()

    # ======================================
    # SHUTDOWN
    # ======================================

    def shutdown(self):

        if not self.running:
            return

        logger.info(
            "Shutting down SentinelX Agent..."
        )

        self.stop_event.set()

        self.stop_collectors()

        self.communication.disconnect()

        self.running = False

        logger.info(
            "SentinelX Agent stopped"
        )


# ==========================================
# ENTRY POINT
# ==========================================

def main():

    agent = SentinelXAgent()

    agent.run()


if __name__ == "__main__":

    main()