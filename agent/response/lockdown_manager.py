import os
import json
import hmac
import hashlib
import secrets
import threading
import queue
import logging
import tkinter as tk

from pathlib import Path
from tkinter import messagebox


logger = logging.getLogger(__name__)

CONFIG_FILE = Path(__file__).resolve().parent / "lockdown_config.json"

HASH_NAME = "sha256"
PBKDF2_ITERATIONS = 600_000


class LockdownManager:

    def __init__(self):
        self.locked = False
        self.window = None
        self.ui_thread = None

        self.command_queue = queue.Queue()
        self.state_lock = threading.Lock()

        self.credentials = self._load_credentials()

    # --------------------------------------------------
    # PASSWORD HASHING
    # --------------------------------------------------

    @staticmethod
    def _hash_password(password, salt):
        return hashlib.pbkdf2_hmac(
            HASH_NAME,
            password.encode("utf-8"),
            salt,
            PBKDF2_ITERATIONS
        )

    # --------------------------------------------------
    # LOAD CREDENTIALS
    # --------------------------------------------------

    def _load_credentials(self):

        if not CONFIG_FILE.exists():
            return None

        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as file:
                data = json.load(file)

            required = [
                "password_salt",
                "password_hash",
                "recovery_salt",
                "recovery_hash"
            ]

            if not all(key in data for key in required):
                logger.error("Lockdown credential configuration is incomplete.")
                return None

            return data

        except Exception:
            logger.exception("Could not load lockdown credentials.")
            return None

    # --------------------------------------------------
    # INITIAL CREDENTIAL SETUP
    # --------------------------------------------------

    def setup_credentials(self, password, recovery_code):

        if len(password) < 8:
            raise ValueError("Password must contain at least 8 characters.")

        if len(recovery_code) < 12:
            raise ValueError("Recovery code must contain at least 12 characters.")

        password_salt = secrets.token_bytes(32)
        recovery_salt = secrets.token_bytes(32)

        data = {
            "password_salt": password_salt.hex(),
            "password_hash": self._hash_password(
                password, password_salt
            ).hex(),

            "recovery_salt": recovery_salt.hex(),
            "recovery_hash": self._hash_password(
                recovery_code, recovery_salt
            ).hex()
        }

        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)

        temporary_file = CONFIG_FILE.with_suffix(".tmp")

        with open(temporary_file, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

        os.replace(temporary_file, CONFIG_FILE)

        self.credentials = data

    # --------------------------------------------------
    # VERIFY PASSWORD / RECOVERY CODE
    # --------------------------------------------------

    def verify_credentials(self, entered_value, recovery=False):

        if not self.credentials:
            return False

        if recovery:
            salt_key = "recovery_salt"
            hash_key = "recovery_hash"
        else:
            salt_key = "password_salt"
            hash_key = "password_hash"

        try:
            salt = bytes.fromhex(self.credentials[salt_key])
            expected_hash = bytes.fromhex(self.credentials[hash_key])

            actual_hash = self._hash_password(entered_value, salt)

            return hmac.compare_digest(
                actual_hash,
                expected_hash
            )

        except Exception:
            logger.exception("Credential verification failed.")
            return False

    # --------------------------------------------------
    # START LOCKDOWN
    # --------------------------------------------------

    def start_lockdown(self):

        with self.state_lock:

            if self.locked:
                return False

            if not self.credentials:
                logger.error(
                    "Lockdown cannot start: credentials are not configured."
                )
                return False

            self.locked = True

        self.command_queue.put("LOCK")

        if self.ui_thread is None or not self.ui_thread.is_alive():

            self.ui_thread = threading.Thread(
                target=self._run_lock_screen,
                daemon=True,
                name="SentinelX-Lockdown"
            )

            self.ui_thread.start()

        return True

    # --------------------------------------------------
    # UNLOCK
    # --------------------------------------------------

    def unlock(self, entered_value, recovery=False):

        if not self.verify_credentials(entered_value, recovery):
            return False

        with self.state_lock:
            self.locked = False

        self.command_queue.put("UNLOCK")

        return True

    # --------------------------------------------------
    # LOCK SCREEN
    # --------------------------------------------------

    def _run_lock_screen(self):

        try:
            self.window = tk.Tk()

            self.window.title("SentinelX Endpoint Protection")

            self.window.attributes("-fullscreen", True)
            self.window.attributes("-topmost", True)

            self.window.configure(bg="#101827")

            self.window.protocol(
                "WM_DELETE_WINDOW",
                self._window_close_attempt
            )

            self._build_lock_screen()

            self.window.after(200, self._process_commands)

            self.window.mainloop()

        except Exception:
            logger.exception("Lock screen could not start.")

        finally:
            self.window = None

    # --------------------------------------------------
    # BUILD UI
    # --------------------------------------------------

    def _build_lock_screen(self):

        main = tk.Frame(
            self.window,
            bg="#101827"
        )

        main.place(
            relx=0.5,
            rely=0.5,
            anchor="center"
        )

        tk.Label(
            main,
            text="SENTINELX",
            font=("Segoe UI", 34, "bold"),
            fg="#D6B56D",
            bg="#101827"
        ).pack(pady=(0, 10))

        tk.Label(
            main,
            text="ENDPOINT LOCKED",
            font=("Segoe UI", 22, "bold"),
            fg="white",
            bg="#101827"
        ).pack(pady=10)

        tk.Label(
            main,
            text="This endpoint has been locked by SentinelX.",
            font=("Segoe UI", 12),
            fg="#AAB4C3",
            bg="#101827"
        ).pack(pady=8)

        tk.Label(
            main,
            text="Enter your local password to unlock.",
            font=("Segoe UI", 11),
            fg="#AAB4C3",
            bg="#101827"
        ).pack(pady=(20, 8))

        self.password_entry = tk.Entry(
            main,
            show="*",
            font=("Segoe UI", 14),
            width=30,
            justify="center"
        )

        self.password_entry.pack(pady=10)
        self.password_entry.focus_set()

        self.status_label = tk.Label(
            main,
            text="",
            font=("Segoe UI", 10),
            fg="#FF7777",
            bg="#101827"
        )

        self.status_label.pack(pady=5)

        tk.Button(
            main,
            text="UNLOCK ENDPOINT",
            font=("Segoe UI", 11, "bold"),
            bg="#D6B56D",
            fg="#101827",
            activebackground="#E8CB8C",
            relief="flat",
            padx=25,
            pady=10,
            command=self._handle_password
        ).pack(pady=15)

        tk.Button(
            main,
            text="Use Emergency Recovery Code",
            font=("Segoe UI", 10),
            bg="#263449",
            fg="white",
            activebackground="#34465F",
            relief="flat",
            padx=15,
            pady=8,
            command=self._show_recovery_input
        ).pack(pady=5)

        self.password_entry.bind(
            "<Return>",
            lambda event: self._handle_password()
        )

    # --------------------------------------------------
    # PASSWORD HANDLING
    # --------------------------------------------------

    def _handle_password(self):

        value = self.password_entry.get()

        if self.unlock(value):
            self.status_label.config(
                text="Endpoint unlocked.",
                fg="#70D69A"
            )
            self.window.after(500, self.window.destroy)

        else:
            self.password_entry.delete(0, tk.END)

            self.status_label.config(
                text="Incorrect password. Try again.",
                fg="#FF7777"
            )

    # --------------------------------------------------
    # RECOVERY CODE INPUT
    # --------------------------------------------------

    def _show_recovery_input(self):

        dialog = tk.Toplevel(self.window)

        dialog.title("Emergency Recovery")
        dialog.configure(bg="#101827")
        dialog.attributes("-topmost", True)
        dialog.resizable(False, False)

        dialog.transient(self.window)
        dialog.grab_set()

        tk.Label(
            dialog,
            text="Enter Emergency Recovery Code",
            font=("Segoe UI", 12, "bold"),
            fg="white",
            bg="#101827"
        ).pack(padx=25, pady=(20, 10))

        recovery_entry = tk.Entry(
            dialog,
            show="*",
            font=("Segoe UI", 12),
            width=30,
            justify="center"
        )

        recovery_entry.pack(padx=25, pady=10)
        recovery_entry.focus_set()

        def verify_recovery():

            value = recovery_entry.get()

            if self.unlock(value, recovery=True):
                dialog.destroy()
                self.window.after(500, self.window.destroy)

            else:
                recovery_entry.delete(0, tk.END)

                messagebox.showerror(
                    "Recovery Failed",
                    "Incorrect recovery code.",
                    parent=dialog
                )

        tk.Button(
            dialog,
            text="RECOVER AND UNLOCK",
            command=verify_recovery,
            bg="#D6B56D",
            fg="#101827",
            relief="flat",
            padx=15,
            pady=8
        ).pack(pady=(10, 20))

        recovery_entry.bind(
            "<Return>",
            lambda event: verify_recovery()
        )

    # --------------------------------------------------
    # WINDOW CLOSE HANDLING
    # --------------------------------------------------

    def _window_close_attempt(self):

        messagebox.showinfo(
            "SentinelX",
            "Please unlock the endpoint using your password or recovery code.",
            parent=self.window
        )

    # --------------------------------------------------
    # PROCESS COMMANDS
    # --------------------------------------------------

    def _process_commands(self):

        if not self.window:
            return

        try:
            while True:

                command = self.command_queue.get_nowait()

                if command == "UNLOCK":

                    if self.window.winfo_exists():
                        self.window.destroy()

                    return

        except queue.Empty:
            pass

        if self.window and self.window.winfo_exists():
            self.window.after(200, self._process_commands)

    # --------------------------------------------------
    # STATUS
    # --------------------------------------------------

    def is_locked(self):

        with self.state_lock:
            return self.locked