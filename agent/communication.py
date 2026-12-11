import socketio
import logging
import threading
import uuid

from .config import (
    SERVER_URL,
    CONNECTION_TIMEOUT,
    get_pc_name,
    get_local_ip
)

from .event_queue import EventQueue


class AgentCommunication:

    ALLOWED_RESPONSE_COMMANDS = {
        "LOCK",
        "UNLOCK"
    }

    def __init__(self):

        self.logger = logging.getLogger("SentinelX.Communication")

        self.queue = EventQueue()

        self.sio = socketio.Client(
            reconnection=True,
            reconnection_attempts=0,
            reconnection_delay=2,
            reconnection_delay_max=10,
            logger=False,
            engineio_logger=False
        )

        self.connection_lock = threading.RLock()
        self.flush_lock = threading.Lock()

        # Monitoring configuration
        self.monitoring_config = None
        self.config_lock = threading.RLock()
        self.monitoring_config_callback = None

        # Endpoint response command callback
        self.response_command_callback = None
        self.response_lock = threading.RLock()

        self.ACKNOWLEDGED_EVENTS = {
            "usb_inserted",
            "file_event",
            "process_event",
            "heartbeat"
        }

        self._register_events()

    # ======================================
    # SOCKET EVENTS
    # ======================================

    def _register_events(self):

        @self.sio.event
        def connect():

            self.logger.info("Connected to SentinelX server")

            try:

                acknowledgement = self.sio.call(
                    "agent_online",
                    {
                        "pc_name": get_pc_name(),
                        "ip_address": get_local_ip()
                    },
                    timeout=10
                )

                if (
                    isinstance(acknowledgement, dict)
                    and acknowledgement.get("success") is True
                ):

                    self.logger.info(
                        "Agent registered successfully"
                    )

                else:

                    self.logger.warning(
                        "Agent registration was not confirmed"
                    )

            except Exception as error:

                self.logger.error(
                    "Agent registration failed: %s",
                    error
                )

            # Request endpoint-specific monitoring configuration
            monitoring = self.request_monitoring_config()

            # Apply configuration if callback is already registered
            if monitoring:

                with self.config_lock:
                    callback = self.monitoring_config_callback

                if callback:

                    try:
                        callback(monitoring)

                    except Exception:

                        self.logger.exception(
                            "Failed to apply monitoring configuration"
                        )

            # Synchronize pending events
            threading.Thread(
                target=self.flush_queue,
                daemon=True
            ).start()

        @self.sio.event
        def disconnect():

            self.logger.warning("Disconnected from server")

        @self.sio.event
        def connect_error(data):

            self.logger.warning(
                "Connection error: %s",
                data
            )

        # ======================================
        # LIVE MONITORING CONFIGURATION UPDATE
        # ======================================

        @self.sio.on("monitoring_config_updated")
        def handle_monitoring_config_updated(data):

            try:

                if not isinstance(data, dict):

                    self.logger.warning(
                        "Invalid monitoring update received"
                    )

                    return

                monitoring = data.get("monitoring")

                if not isinstance(monitoring, dict):

                    self.logger.warning(
                        "Monitoring update has invalid configuration"
                    )

                    return

                with self.config_lock:

                    self.monitoring_config = monitoring
                    callback = self.monitoring_config_callback

                self.logger.info(
                    "Live monitoring configuration received"
                )

                if callback:

                    callback(monitoring)

                else:

                    self.logger.warning(
                        "Monitoring configuration received, "
                        "but no callback is registered yet"
                    )

            except Exception:

                self.logger.exception(
                    "Failed to process live monitoring configuration"
                )

        # ======================================
        # ENDPOINT RESPONSE COMMAND
        # ======================================

        @self.sio.on("response_command")
        def handle_response_command(data):

            command_id = None
            command = None

            try:

                if not isinstance(data, dict):

                    self.logger.warning(
                        "Invalid response command received"
                    )

                    return

                command_id = data.get("command_id")
                command = str(data.get("command", "")).upper().strip()

                target_pc = data.get("pc_name")

                # Validate command ID
                if (
                    not isinstance(command_id, str)
                    or not command_id.strip()
                    or len(command_id) > 100
                ):

                    self.logger.warning(
                        "Response command rejected: invalid command ID"
                    )

                    return

                # Validate command type
                if command not in self.ALLOWED_RESPONSE_COMMANDS:

                    self.logger.warning(
                        "Unsupported response command rejected: %s",
                        command
                    )

                    self._send_response_ack(
                        command_id,
                        command,
                        False,
                        "Unsupported response command"
                    )

                    return

                # Validate target endpoint if supplied
                if target_pc and target_pc != get_pc_name():

                    self.logger.warning(
                        "Response command target mismatch"
                    )

                    self._send_response_ack(
                        command_id,
                        command,
                        False,
                        "Command target does not match this endpoint"
                    )

                    return

                with self.response_lock:
                    callback = self.response_command_callback

                if callback is None:

                    self.logger.warning(
                        "Response command received but no handler is registered"
                    )

                    self._send_response_ack(
                        command_id,
                        command,
                        False,
                        "Response command handler is unavailable"
                    )

                    return

                self.logger.info(
                    "Received response command: %s | ID: %s",
                    command,
                    command_id
                )

                # Execute only through the registered response manager
                result = callback(command, data)

                if not isinstance(result, dict):

                    result = {
                        "success": bool(result),
                        "message": "Response command processed"
                    }

                success = result.get("success") is True

                message = str(
                    result.get("message", "Command processed")
                )[:500]

                self._send_response_ack(
                    command_id,
                    command,
                    success,
                    message
                )

            except Exception as error:

                self.logger.exception(
                    "Response command processing failed"
                )

                if command_id:

                    self._send_response_ack(
                        command_id,
                        command or "UNKNOWN",
                        False,
                        str(error)[:500]
                    )

    # ======================================
    # RESPONSE COMMAND ACKNOWLEDGEMENT
    # ======================================

    def _send_response_ack(
        self,
        command_id,
        command,
        success,
        message
    ):

        if not self.sio.connected:

            self.logger.warning(
                "Cannot acknowledge response command while disconnected"
            )

            return False

        acknowledgement = {
            "command_id": command_id,
            "command": command,
            "pc_name": get_pc_name(),
            "ip_address": get_local_ip(),
            "success": bool(success),
            "status": "SUCCESS" if success else "FAILED",
            "message": str(message)[:500]
        }

        try:

            self.sio.emit(
                "response_command_ack",
                acknowledgement
            )

            self.logger.info(
                "Response command acknowledgement sent: %s | %s",
                command_id,
                acknowledgement["status"]
            )

            return True

        except Exception:

            self.logger.exception(
                "Failed to send response command acknowledgement"
            )

            return False

    # ======================================
    # RESPONSE COMMAND CALLBACK
    # ======================================

    def set_response_command_callback(self, callback):

        with self.response_lock:

            self.response_command_callback = callback

        self.logger.info(
            "Response command callback registered"
        )

    # ======================================
    # MONITORING CONFIGURATION
    # ======================================

    def request_monitoring_config(self):

        if not self.sio.connected:
            return None

        try:

            response = self.sio.call(
                "get_monitoring_config",
                timeout=10
            )

            if not isinstance(response, dict):

                self.logger.warning(
                    "Invalid monitoring configuration response"
                )

                return None

            if response.get("success") is not True:

                self.logger.warning(
                    "Monitoring configuration request failed: %s",
                    response.get("message")
                )

                return None

            monitoring = response.get("monitoring")

            if not isinstance(monitoring, dict):

                self.logger.warning(
                    "Monitoring configuration is invalid"
                )

                return None

            with self.config_lock:

                self.monitoring_config = monitoring

            self.logger.info(
                "Monitoring configuration received for %s",
                response.get("pc_name")
            )

            return monitoring

        except Exception as error:

            self.logger.error(
                "Monitoring configuration request error: %s",
                error
            )

            return None

    def get_monitoring_config(self):

        with self.config_lock:

            if self.monitoring_config is None:
                return None

            return dict(self.monitoring_config)

    # ======================================
    # REGISTER MONITORING CALLBACK
    # ======================================

    def set_monitoring_config_callback(self, callback):

        with self.config_lock:

            self.monitoring_config_callback = callback

    # ======================================
    # CONNECTION
    # ======================================

    @property
    def connected(self):

        return self.sio.connected

    def connect(self):

        with self.connection_lock:

            if self.sio.connected:
                return True

            try:

                self.sio.connect(
                    SERVER_URL,
                    wait_timeout=CONNECTION_TIMEOUT
                )

                return True

            except Exception as error:

                self.logger.warning(
                    "Server unavailable: %s",
                    error
                )

                return False

    def ensure_connected(self):

        if not self.sio.connected:
            self.connect()

    # ======================================
    # EVENT TRANSMISSION
    # ======================================

    def send_event(self, event_type, data):

        data = dict(data or {})

        event_id = data.get("event_id") or str(uuid.uuid4())

        data["event_id"] = event_id

        # Acknowledgment-based transmission
        if event_type in self.ACKNOWLEDGED_EVENTS:

            if self.sio.connected:

                try:

                    acknowledgement = self.sio.call(
                        event_type,
                        data,
                        timeout=10
                    )

                    if (
                        isinstance(acknowledgement, dict)
                        and acknowledgement.get("success") is True
                    ):

                        self.logger.info(
                            "%s event confirmed: %s",
                            event_type,
                            event_id
                        )

                        return True

                    self.logger.warning(
                        "Server did not confirm event: %s",
                        event_id
                    )

                except Exception as error:

                    self.logger.warning(
                        "%s transmission failed: %s",
                        event_type,
                        error
                    )

            # Queue using the same event ID
            try:

                self.queue.enqueue(
                    event_type,
                    data,
                    event_id=event_id
                )

                self.logger.warning(
                    "Event queued for retry: %s | ID: %s",
                    event_type,
                    event_id
                )

                return False

            except Exception as error:

                self.logger.error(
                    "Unable to queue event %s: %s",
                    event_id,
                    error
                )

                return False

        # Non-acknowledged events
        if not self.sio.connected:

            self.logger.warning(
                "Cannot send unacknowledged event while disconnected: %s",
                event_type
            )

            return False

        try:

            self.sio.emit(event_type, data)

            return True

        except Exception as error:

            self.logger.error(
                "Event transmission failed: %s",
                error
            )

            return False

    # ======================================
    # QUEUE SYNCHRONIZATION
    # ======================================

    def flush_queue(self):

        if not self.sio.connected:
            return

        if not self.flush_lock.acquire(blocking=False):
            return

        try:

            pending_events = self.queue.get_all()

            if not pending_events:
                return

            self.logger.info(
                "Found %s pending events",
                len(pending_events)
            )

            for event in pending_events:

                if not self.sio.connected:
                    break

                event_id = event.get("id")
                event_type = event.get("event_type")
                data = dict(event.get("data") or {})

                if not event_id or not event_type:

                    self.logger.error(
                        "Invalid queued event found"
                    )

                    break

                if event_type not in self.ACKNOWLEDGED_EVENTS:

                    self.logger.error(
                        "Unsupported queued event type: %s",
                        event_type
                    )

                    break

                data["event_id"] = event_id

                try:

                    acknowledgement = self.sio.call(
                        event_type,
                        data,
                        timeout=10
                    )

                    if (
                        isinstance(acknowledgement, dict)
                        and acknowledgement.get("success") is True
                    ):

                        self.queue.remove(event_id)

                        self.logger.info(
                            "Event synchronized: %s | ID: %s",
                            event_type,
                            event_id
                        )

                    else:

                        self.logger.warning(
                            "Server did not confirm event: %s",
                            event_id
                        )

                        break

                except Exception as error:

                    self.logger.error(
                        "Synchronization failed for %s: %s",
                        event_id,
                        error
                    )

                    break

            if self.queue.is_empty():

                self.logger.info(
                    "Offline event queue is empty"
                )

            else:

                self.logger.warning(
                    "%s events still pending",
                    self.queue.count()
                )

        except Exception as error:

            self.logger.error(
                "Queue synchronization error: %s",
                error
            )

        finally:

            self.flush_lock.release()

    # ======================================
    # STATUS
    # ======================================

    def get_status(self):

        return {
            "connected": self.connected,
            "pending_events": self.queue.count(),
            "server": SERVER_URL,
            "monitoring_config_received": (
                self.monitoring_config is not None
            ),
            "response_command_handler_registered": (
                self.response_command_callback is not None
            )
        }

    # ======================================
    # SHUTDOWN
    # ======================================

    def disconnect(self):

        try:

            if self.sio.connected:
                self.sio.disconnect()

        except Exception as error:

            self.logger.error(
                "Disconnect error: %s",
                error
            )