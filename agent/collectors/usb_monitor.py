import time
import re
import threading
import socket
import pythoncom

from datetime import datetime

try:
    import wmi
except ImportError:
    wmi = None


class USBMonitor:

    def __init__(self, send_event, interval=3):

        self.send_event = send_event
        self.interval = interval

        self.known_devices = {}

        self.running = False
        self.thread = None

    # ----------------------------------------
    # Utility Functions
    # ----------------------------------------

    def now_str(self):

        # Store timestamps in UTC.
        return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    def get_pc_name(self):

        return socket.gethostname()

    def get_local_ip(self):

        try:

            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))

            ip = s.getsockname()[0]

            s.close()

            return ip

        except Exception:
            return "Unknown"

    # ----------------------------------------
    # Serial Normalization
    # ----------------------------------------

    def normalize_serial(self, serial):

        if not serial:
            return ""

        serial = str(serial).strip().upper()

        # Windows sometimes appends &0.
        if serial.endswith("&0"):
            serial = serial[:-2]

        return serial

    # ----------------------------------------
    # Extract USB Information
    # ----------------------------------------

    def parse_usb_info(self, pnp_id):

        vid = "Unknown"
        pid = "Unknown"
        serial = "Unknown"

        try:

            pnp_id = str(pnp_id).strip()

            vid_match = re.search(
                r"VID_([0-9A-F]{4})",
                pnp_id,
                re.I
            )

            pid_match = re.search(
                r"PID_([0-9A-F]{4})",
                pnp_id,
                re.I
            )

            if vid_match:
                vid = vid_match.group(1).upper()

            if pid_match:
                pid = pid_match.group(1).upper()

            parts = pnp_id.split("\\")

            if len(parts) >= 3:

                serial = self.normalize_serial(parts[-1])

        except Exception as e:

            print("[USB PARSE ERROR]", e)

        return vid, pid, serial

    # ----------------------------------------
    # Build USB Hardware Information Map
    # ----------------------------------------

    def get_usb_hardware_map(self, connection):

        hardware_map = {}

        try:

            for device in connection.Win32_PnPEntity():

                try:

                    pnp_id = str(
                        getattr(device, "PNPDeviceID", "") or ""
                    )

                    upper_id = pnp_id.upper()

                    # Only inspect USB hardware identifiers.
                    if not (
                        upper_id.startswith("USB\\")
                        or upper_id.startswith("USBSTOR\\")
                    ):
                        continue

                    vid, pid, serial = self.parse_usb_info(pnp_id)

                    if serial == "Unknown":
                        continue

                    if vid == "Unknown" or pid == "Unknown":
                        continue

                    hardware_map[serial] = {
                        "vid": vid,
                        "pid": pid,
                        "serial": serial,
                        "pnp_device_id": pnp_id
                    }

                except Exception as e:

                    print("[USB HARDWARE ENTRY ERROR]", e)

        except Exception as e:

            print("[USB HARDWARE MAP ERROR]", e)

        return hardware_map

    # ----------------------------------------
    # Get Connected USB Storage Devices
    # ----------------------------------------

    def get_current_devices(self):

        if wmi is None:

            raise RuntimeError(
                "WMI is unavailable. Install using: "
                "python -m pip install WMI"
            )

        devices = {}

        connection = wmi.WMI()

        # Read hardware VID/PID information first.
        hardware_map = self.get_usb_hardware_map(connection)

        for disk in connection.Win32_DiskDrive():

            try:

                interface = str(
                    getattr(disk, "InterfaceType", "") or ""
                ).upper()

                pnp_id = str(
                    getattr(disk, "PNPDeviceID", "") or ""
                )

                upper_pnp = pnp_id.upper()

                if not (
                    interface == "USB"
                    or "USBSTOR" in upper_pnp
                ):
                    continue

                device_name = str(
                    getattr(disk, "Caption", "Unknown")
                )

                model = str(
                    getattr(disk, "Model", "Unknown")
                )

                # Extract information from disk identifier.
                disk_vid, disk_pid, disk_serial = (
                    self.parse_usb_info(pnp_id)
                )

                serial_key = self.normalize_serial(disk_serial)

                # Start with the disk's available identifiers.
                vid = disk_vid
                pid = disk_pid
                serial = disk_serial

                # Match against PnP hardware information.
                hardware_info = hardware_map.get(serial_key)

                if hardware_info:

                    if vid == "Unknown":
                        vid = hardware_info["vid"]

                    if pid == "Unknown":
                        pid = hardware_info["pid"]

                    if serial == "Unknown":
                        serial = hardware_info["serial"]

                # Use the best available device identifier.
                device_id = (
                    pnp_id
                    or serial
                    or device_name
                )

                devices[device_id] = {

                    "pc_name": self.get_pc_name(),

                    "ip_address": self.get_local_ip(),

                    "device_name": device_name,

                    "model": model,

                    "pnp_device_id": pnp_id,

                    "vid": vid,

                    "pid": pid,

                    "serial": serial

                }

            except Exception as e:

                print("[USB DEVICE ERROR]", e)

        return devices

    # ----------------------------------------
    # USB Scanning
    # ----------------------------------------

    def scan(self):

        try:

            current_devices = self.get_current_devices()

            # Detect inserted USB devices.
            for device_id, info in current_devices.items():

                if device_id not in self.known_devices:

                    data = info.copy()

                    data["event"] = "USB_INSERTED"
                    data["time"] = self.now_str()

                    print("\n============================")
                    print("USB INSERTED")
                    print("DEVICE :", data["device_name"])
                    print("MODEL  :", data["model"])
                    print("VID    :", data["vid"])
                    print("PID    :", data["pid"])
                    print("SERIAL :", data["serial"])
                    print("============================")

                    self.send_event("usb_inserted", data)

            # Detect removed USB devices.
            for device_id, info in self.known_devices.items():

                if device_id not in current_devices:

                    data = info.copy()

                    data["event"] = "USB_REMOVED"
                    data["time"] = self.now_str()

                    print("\n============================")
                    print("USB REMOVED")
                    print("DEVICE :", data["device_name"])
                    print("SERIAL :", data["serial"])
                    print("============================")

                    self.send_event("usb_removed", data)

            self.known_devices = current_devices

        except Exception as e:

            print("[USB MONITOR ERROR]", e)

    # ----------------------------------------
    # Start USB Monitoring Thread
    # ----------------------------------------

    def start(self):

        if self.running:
            return

        self.running = True

        def monitor():

            print("[USB MONITOR] Started")

            pythoncom.CoInitialize()

            try:

                # Initial baseline.
                try:

                    self.known_devices = self.get_current_devices()

                    print(
                        f"[USB MONITOR] Baseline loaded: "
                        f"{len(self.known_devices)} device(s)"
                    )

                except Exception as e:

                    print("[USB BASELINE ERROR]", e)

                while self.running:

                    self.scan()

                    time.sleep(self.interval)

            finally:

                pythoncom.CoUninitialize()

                print("[USB MONITOR] COM resources released")

        self.thread = threading.Thread(
            target=monitor,
            name="USBMonitorThread",
            daemon=True
        )

        self.thread.start()

    # ----------------------------------------
    # Stop USB Monitoring
    # ----------------------------------------

    def stop(self):

        self.running = False

        if self.thread:

            self.thread.join(timeout=5)

        print("[USB MONITOR] Stopped")