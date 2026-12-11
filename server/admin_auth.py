import os
import json
import hmac
import hashlib
import secrets
import getpass
import argparse

from pathlib import Path


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

AUTH_FILE = BASE_DIR / "admin_auth.json"

HASH_ALGORITHM = "sha256"
ITERATIONS = 600_000

PASSWORD_MIN_LENGTH = 12


# ==========================================
# PASSWORD HASHING
# ==========================================

def generate_password_hash(password, salt=None):

    if salt is None:
        salt = secrets.token_bytes(32)

    password_hash = hashlib.pbkdf2_hmac(
        HASH_ALGORITHM,
        password.encode("utf-8"),
        salt,
        ITERATIONS
    )

    return {
        "salt": salt.hex(),
        "password_hash": password_hash.hex(),
        "iterations": ITERATIONS,
        "algorithm": HASH_ALGORITHM
    }


# ==========================================
# CREATE ADMIN CREDENTIALS
# ==========================================

def setup_admin_password():

    if AUTH_FILE.exists():

        print("\n[!] Admin credentials already exist.")
        print("[!] Refusing to overwrite them.")
        return False

    print("\n======================================")
    print("     SENTINELX ADMIN SETUP")
    print("======================================")

    password = getpass.getpass(
        "\nCreate administrator password: "
    )

    confirm_password = getpass.getpass(
        "Confirm administrator password: "
    )

    if password != confirm_password:

        print("\n[ERROR] Passwords do not match.")
        return False

    if len(password) < PASSWORD_MIN_LENGTH:

        print(
            f"\n[ERROR] Password must contain at least "
            f"{PASSWORD_MIN_LENGTH} characters."
        )

        return False

    credentials = generate_password_hash(password)

    data = {
        "username": "admin",
        "password": credentials,
        "created_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat()
    }

    temporary_file = AUTH_FILE.with_suffix(".tmp")

    try:

        with open(
            temporary_file,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(data, file, indent=4)

        os.replace(temporary_file, AUTH_FILE)

        print("\n[+] Administrator credentials created.")
        print("[+] Password hash stored successfully.")
        print("[+] Plaintext password was not saved.")

        return True

    except Exception as error:

        if temporary_file.exists():
            temporary_file.unlink()

        print(f"\n[ERROR] Could not save credentials: {error}")

        return False


# ==========================================
# VERIFY ADMIN PASSWORD
# ==========================================

def verify_admin_password(password):

    if not AUTH_FILE.exists():
        return False

    try:

        with open(
            AUTH_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        stored = data["password"]

        salt = bytes.fromhex(stored["salt"])

        expected_hash = stored["password_hash"]

        iterations = int(stored["iterations"])

        algorithm = stored["algorithm"]

        if algorithm != HASH_ALGORITHM:
            return False

        calculated_hash = hashlib.pbkdf2_hmac(
            algorithm,
            password.encode("utf-8"),
            salt,
            iterations
        ).hex()

        return hmac.compare_digest(
            calculated_hash,
            expected_hash
        )

    except Exception:

        return False


# ==========================================
# COMMAND LINE SETUP
# ==========================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--setup",
        action="store_true",
        help="Create SentinelX administrator credentials"
    )

    args = parser.parse_args()

    if args.setup:
        setup_admin_password()

    else:
        parser.print_help()