import logging
import time

from agent.response.lockdown_manager import LockdownManager


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


def main():

    print("\n======================================")
    print("       SENTINELX LOCKDOWN TEST")
    print("======================================")

    manager = LockdownManager()

    if not manager.credentials:
        print("\n[ERROR] Lockdown credentials were not found.")
        print("Run this first:")
        print("python -m agent.response.setup_lockdown")
        return

    print("\n[+] Credentials loaded.")
    print("[+] Starting the local lock screen...")
    print("[!] Unlock with your local password or recovery code.")
    print("[!] This test does not send commands to the server.")
    print("[!] Keep this terminal open while testing.")

    if not manager.start_lockdown():
        print("\n[ERROR] Could not start the lock screen.")
        return

    try:
        while manager.is_locked():
            time.sleep(0.5)

        print("\n[+] Endpoint unlocked successfully.")

    except KeyboardInterrupt:
        print("\n[!] Test interrupted.")
        print("[!] If the lock screen is still visible, unlock it")
        print("    using your password or emergency recovery code.")


if __name__ == "__main__":
    main()
