import pyodbc

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash
)

from auth import role_required
from db import get_connection

admin_users = Blueprint("admin_users", __name__)


# VIEW AND FILTER USERS

@admin_users.route("/admin/users")
@role_required("Admin")
def users():

    search = request.args.get("search", "").strip()
    role = request.args.get("role", "")
    status = request.args.get("status", "")

    query = """
        SELECT UserID, Email, Role, IsActive, CreatedDate
        FROM Users
        WHERE 1 = 1
    """

    params = []

    if search:
        query += " AND Email LIKE ?"
        params.append("%" + search + "%")

    if role in ("Admin", "Client", "Freelancer"):
        query += " AND Role = ?"
        params.append(role)

    if status in ("0", "1"):
        query += " AND IsActive = ?"
        params.append(int(status))

    query += " ORDER BY UserID DESC"

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute(query, *params)

        records = cursor.fetchall()

        return render_template(
            "admin_users.html",
            users=records,
            search=search,
            role=role,
            status=status
        )

    except pyodbc.Error:

        return "Unable to load user accounts.", 500

    finally:

        if connection is not None:
            connection.close()


# ACTIVATE OR DEACTIVATE USERS

@admin_users.route(
    "/admin/users/<int:user_id>/status",
    methods=["POST"]
)
@role_required("Admin")
def update_status(user_id):

    active = request.form.get("active")

    if active not in ("0", "1"):
        return "Invalid account status.", 400

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            UPDATE Users
            SET IsActive = ?
            OUTPUT INSERTED.UserID
            WHERE UserID = ?
            AND Role <> 'Admin'
        """, (int(active), user_id))

        updated = cursor.fetchone()

        if not updated:

            connection.rollback()

            flash("Account not found or protected.")

        else:

            connection.commit()

            flash("Account status updated successfully.")

        return redirect(url_for("admin_users.users"))

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        return "Unable to update account.", 500

    finally:

        if connection is not None:
            connection.close()