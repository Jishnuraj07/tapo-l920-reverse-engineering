"""Save your TP-Link (Tapo app) login for the tapo-l920 MCP server.

Stores the email and password in Windows Credential Manager under the
service name "tapo-l920". Nothing is written to files or printed.

Run:  .venv\\Scripts\\python.exe agent\\store_login.py
"""

from __future__ import annotations

import getpass
import sys

import keyring

SERVICE = "tapo-l920"


def looks_like_email(value: str) -> bool:
    name, _, domain = value.partition("@")
    return bool(name) and "." in domain and " " not in value


def main() -> None:
    print("Save your TP-Link login (the one you use in the Tapo app).")
    print("Your email is shown as you type. Your password stays hidden.\n")

    while True:
        email = input("Step 1 of 2 - TP-Link email: ").strip()
        if looks_like_email(email):
            break
        print("  That doesn't look like an email address. Please try again.\n")

    while True:
        password = getpass.getpass("Step 2 of 2 - TP-Link password (hidden): ")
        if not password:
            print("  The password can't be empty.\n")
            continue
        if password == getpass.getpass("Type the password again to confirm (hidden): "):
            break
        print("  The two passwords didn't match. Please try again.\n")

    keyring.set_password(SERVICE, "username", email)
    keyring.set_password(SERVICE, "password", password)
    print("\nSaved. You can tell Claude to test it now.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Nothing was changed.")
        sys.exit(1)
