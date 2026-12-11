import getpass
import secrets

from pathlib import Path

from agent.response.lockdown_manager import LockdownManager, CONFIG_FILE


def main():

    print("\n===================================")
    print("       SENTINELX LOCKDOWN SETUP")
    print("===================================\n")

    if CONFIG_FILE.exists():
        print("[!] Lockdown credentials already exist.")
        print("[!] Setup cancelled to prevent accidental replacement.")
        return

    manager = LockdownManager()

    print("Create a local password (minimum 8 characters).")

    while True:

        password = getpass.getpass("\nEnter lockdown password: ")
        confirm = getpass.getpass("Confirm lockdown password: ")

        if len(password) < 8:
            print("[!] Password must contain at least 8 characters.")
            continue

        if password != confirm:
            print("[!] Passwords do not match.")
            continue

        break

    print("\nCreate an emergency recovery code.")
    print("It must contain at least 12 characters.")

    while True:

        recovery_code = getpass.getpass(
            "\nEnter emergency recovery code: "
        )

        recovery_confirm = getpass.getpass(
            "Confirm emergency recovery code: "
        )

        if len(recovery_code) < 12:
            print("[!] Recovery code must contain at least 12 characters.")
            continue

        if recovery_code != recovery_confirm:
            print("[!] Recovery codes do not match.")
            continue

        break

    try:

        manager.setup_credentials(
            password=password,
            recovery_code=recovery_code
        )

        print("\n[+] Lockdown credentials configured successfully.")
        print("[+] Password hash saved locally.")
        print("[+] Recovery code hash saved locally.")
        print("[!] Store your recovery code somewhere safe.")
        print("[!] Do not share it or store it in the project folder.")

    except Exception as error:

        print(f"\n[!] Setup failed: {error}")


if __name__ == "__main__":
    main()