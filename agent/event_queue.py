import json
import uuid
import threading
from pathlib import Path

from .config import QUEUE_FILE


class EventQueue:

    def __init__(self, queue_file=None):

        self.queue_file = Path(queue_file or QUEUE_FILE)
        self.lock = threading.RLock()

        self.queue_file.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self._initialize()

    # ======================================
    # INITIALIZATION
    # ======================================

    def _initialize(self):

        with self.lock:

            if not self.queue_file.exists():
                self._write([])

    # ======================================
    # READ JSON
    # ======================================

    def _read(self):

        try:

            with open(
                self.queue_file,
                "r",
                encoding="utf-8"
            ) as file:

                data = json.load(file)

                if isinstance(data, list):
                    return data

        except json.JSONDecodeError as error:

            backup_file = self.queue_file.with_suffix(".corrupt")

            if self.queue_file.exists():
                self.queue_file.replace(backup_file)

            raise RuntimeError(
                f"Queue JSON is corrupted. Backup: {backup_file}"
            ) from error

        except OSError as error:

            raise RuntimeError(
                f"Unable to read event queue: {error}"
            ) from error

        raise RuntimeError("Invalid event queue format")

    # ======================================
    # WRITE JSON
    # ======================================

    def _write(self, data):

        temp_file = self.queue_file.with_suffix(".tmp")

        with open(
            temp_file,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                data,
                file,
                indent=2,
                default=str
            )

            file.flush()

        temp_file.replace(self.queue_file)

    # ======================================
    # ADD EVENT
    # ======================================

    def enqueue(self, event_type, data, event_id=None):

        with self.lock:

            queue = self._read()

            # Preserve an existing event ID.
            event_id = event_id or str(uuid.uuid4())

            # Prevent the same event entering the queue twice.
            for existing_event in queue:

                if existing_event.get("id") == event_id:
                    return event_id

            event = {
                "id": event_id,
                "event_type": event_type,
                "data": data
            }

            queue.append(event)

            # Never silently delete older security events.
            self._write(queue)

            return event_id

    # ======================================
    # GET EVENTS
    # ======================================

    def get_all(self):

        with self.lock:
            return self._read()

    # ======================================
    # REMOVE ACKNOWLEDGED EVENT
    # ======================================

    def remove(self, event_id):

        with self.lock:

            queue = self._read()

            updated_queue = [
                event for event in queue
                if event.get("id") != event_id
            ]

            self._write(updated_queue)

    # ======================================
    # QUEUE INFORMATION
    # ======================================

    def count(self):

        with self.lock:
            return len(self._read())

    def is_empty(self):

        return self.count() == 0

    # ======================================
    # CLEAR QUEUE
    # ======================================

    def clear(self):

        with self.lock:
            self._write([])