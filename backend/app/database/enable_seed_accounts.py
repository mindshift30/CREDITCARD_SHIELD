"""Local interactive provisioning only; passwords are never printed or stored in plaintext."""
import argparse
import getpass
import sys
import warnings
from contextlib import contextmanager
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.security import hash_password
from app.database.seed import seed_id
from app.database.session import get_engine
from app.models.schema import User, TENANT_ROLES


@contextmanager
def password_prompt(gui):
    if not gui:
        warnings.simplefilter("error", getpass.GetPassWarning)
        def ask(email):
            print(f"Provision {email}")
            while True:
                password = getpass.getpass("New password (12-128 characters): ")
                confirm = getpass.getpass("Confirm password: ")
                if password == confirm and 12 <= len(password) <= 128:
                    return password
                if not 12 <= len(password) <= 128:
                    print("Password must contain 12-128 characters.")
                else:
                    print("Passwords do not match. Try again.")
        yield ask
        return
    import tkinter as tk
    from tkinter import simpledialog, messagebox
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        def ask(email):
            print(f"Provision {email}")
            while True:
                password = simpledialog.askstring(
                    "CardShield AI - set password",
                    f"{email}\n\nEnter a unique password (12-128 characters):",
                    show="*", parent=root,
                )
                if password is None:
                    raise SystemExit("Cancelled; no account changes saved.")
                if not 12 <= len(password) <= 128:
                    messagebox.showerror("Password length", "Enter 12-128 characters.", parent=root)
                    continue
                confirm = simpledialog.askstring(
                    "CardShield AI - confirm password",
                    f"{email}\n\nRe-enter the same password:",
                    show="*", parent=root,
                )
                if confirm is None:
                    raise SystemExit("Cancelled; no account changes saved.")
                if password == confirm:
                    return password
                messagebox.showerror("Passwords don't match", "Please try again.", parent=root)
        yield ask
    finally:
        root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui", action="store_true", help="Use local masked password dialogs.")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise SystemExit("Run interactively in PowerShell; redirected input is not allowed.")
    url = make_url(get_settings().database_url or "")
    if url.host not in ("localhost", "127.0.0.1", "::1"):
        raise SystemExit("This script only runs on the local demo database.")
    with Session(get_engine()) as db, password_prompt(args.gui) as ask:
        provision(db, ask)
    print("Seed account provisioning completed.")


def provision(db, ask):
    ids = [seed_id("platform-admin")] + [
        seed_id(f"{bank}:{role}") for bank in ("bank-a", "bank-b") for role in TENANT_ROLES
    ]
    users = db.scalars(select(User).where(User.id.in_(ids)).order_by(User.email)).all()
    if len(users) != len(ids):
        raise SystemExit("Run the seed script first.")
    for user in users:
        if user.status == "active":
            print(f"{user.email}: already enabled; skipped")
            continue
        password = ask(user.email)
        user.password_hash = hash_password(password)
        user.status = "active"
        del password
    db.commit()


if __name__ == "__main__":
    main()
