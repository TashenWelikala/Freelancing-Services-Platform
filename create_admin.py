from getpass import getpass
from werkzeug.security import generate_password_hash
from db import get_connection
import pyodbc


def create_admin():

    print("=== Administrator Account Setup ===")

    email = input("Enter admin email: ").strip().lower()
    password = getpass("Enter admin password: ")
    confirm_password = getpass("Confirm password: ")

    if not email or "@" not in email or len(email) > 150:
        print("Invalid email address.")
        return

    if len(password) < 12:
        print("Password must contain at least 12 characters.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    password_hash = generate_password_hash(password)

    connection = None

    try:
        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT UserID
            FROM Users
            WHERE Email = ?
        """, (email,))

        if cursor.fetchone():
            print("An account with this email already exists.")
            return

        cursor.execute("""
            INSERT INTO Users
            (Email, PasswordHash, Role, IsActive)
            VALUES (?, ?, 'Admin', 1)
        """, (email, password_hash))

        connection.commit()

        print("Administrator account created successfully.")

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        print("Failed to create administrator account.")

    finally:

        if connection is not None:
            connection.close()


if __name__ == "__main__":
    create_admin()