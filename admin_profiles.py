import pyodbc

from flask import (
    Blueprint,
    render_template,
    request,
    abort
)

from auth import role_required
from db import get_connection

admin_profiles = Blueprint("admin_profiles", __name__)


@admin_profiles.route("/admin/profiles/<kind>")
@role_required("Admin")
def profiles(kind):

    if kind not in ("clients", "freelancers"):
        abort(404)

    search = request.args.get("search", "").strip()
    search_value = "%" + search + "%"

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        if kind == "clients":

            cursor.execute("""
                SELECT
                    c.ClientID AS ProfileID,
                    c.ClientName AS ProfileName,
                    u.Email,
                    c.Phone,
                    c.ClientType,
                    u.IsActive,
                    u.CreatedDate
                FROM Clients c
                INNER JOIN Users u
                    ON c.UserID = u.UserID
                WHERE c.ClientName LIKE ?
                   OR u.Email LIKE ?
                ORDER BY c.ClientID DESC
            """, (search_value, search_value))

        else:

            cursor.execute("""
                SELECT
                    f.FreelancerID AS ProfileID,
                    f.FullName AS ProfileName,
                    u.Email,
                    f.Phone,
                    f.ProfileTitle,
                    f.HourlyRate,
                    u.IsActive,
                    u.CreatedDate
                FROM Freelancers f
                INNER JOIN Users u
                    ON f.UserID = u.UserID
                WHERE f.FullName LIKE ?
                   OR u.Email LIKE ?
                ORDER BY f.FreelancerID DESC
            """, (search_value, search_value))

        records = cursor.fetchall()

        return render_template(
            "admin_profiles.html",
            profiles=records,
            kind=kind,
            search=search
        )

    except pyodbc.Error:

        return "Unable to load profiles.", 500

    finally:

        if connection is not None:
            connection.close()