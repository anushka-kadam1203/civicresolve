"""Create an officer or admin account for CivicResolve (run locally by the project owner)."""
from getpass import getpass
import re
import sys

import db
from werkzeug.security import generate_password_hash


def main():
    print("CivicResolve - Create Staff Account")
    full_name = input("Full name: ").strip()
    email = input("Email: ").strip().lower()
    role = input("Role (officer/admin): ").strip().lower()
    if not full_name or not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
        print("Please enter a name and valid email address.")
        return 1
    if role not in ("officer", "admin"):
        print("Role must be officer or admin.")
        return 1
    password = getpass("Password (minimum 8 characters): ")
    confirm = getpass("Confirm password: ")
    if len(password) < 8 or password != confirm:
        print("Passwords must match and contain at least 8 characters.")
        return 1

    conn = cursor = None
    try:
        conn = db.get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            print("That email is already registered.")
            return 1
        cursor.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
            (full_name, email, generate_password_hash(password), role),
        )
        conn.commit()
        print(f"Created {role} account for {email}. You can now sign in from the login page.")
        return 0
    except Exception as exc:
        if conn:
            conn.rollback()
        print(f"Could not create account: {exc}")
        return 1
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
