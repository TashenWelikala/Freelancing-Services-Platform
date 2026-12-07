from decimal import Decimal, InvalidOperation
from functools import wraps
import pyodbc

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    abort
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from db import get_connection
from extensions import limiter

auth = Blueprint("auth", __name__)



# ROLE-BASED ACCESS CONTROL


def role_required(*allowed_roles):

    def decorator(function):

        @wraps(function)
        def wrapper(*args, **kwargs):

            user_id = session.get("user_id")

            if not user_id:
                return redirect(url_for("auth.login"))

            try:
                connection = get_connection()

                try:
                    cursor = connection.cursor()

                    cursor.execute("""
                        SELECT Role, IsActive
                        FROM Users
                        WHERE UserID = ?
                    """, (user_id,))

                    user = cursor.fetchone()

                finally:
                    connection.close()

            except pyodbc.Error:
                return "Database connection failed.", 500

            if not user or not user[1]:
                session.clear()
                return redirect(url_for("auth.login"))

            session["role"] = user[0]

            if user[0] not in allowed_roles:
                abort(403)

            return function(*args, **kwargs)

        return wrapper

    return decorator



# REGISTRATION


@auth.route("/register", methods=["GET", "POST"])
@limiter.limit("3 per hour", methods=["POST"])
def register():

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "")

        if role not in ("Client", "Freelancer"):
            return "Invalid account type", 400

        if not full_name or not email or len(password) < 8:
            return "Invalid registration details", 400

        if len(full_name) > 100 or len(email) > 150:
            return "Registration details are too long", 400

        if role == "Client":

            client_type = request.form.get("client_type", "")

            if client_type not in ("Individual", "Organization"):
                return "Invalid client type", 400

        elif role == "Freelancer":

            profile_title = request.form.get(
                "profile_title", ""
            ).strip()

            try:
                hourly_rate = Decimal(
                    request.form.get("hourly_rate", "")
                )
            except InvalidOperation:
                return "Invalid hourly rate", 400

            if not profile_title or len(profile_title) > 150:
                return "Invalid professional title", 400

            if not hourly_rate.is_finite() or not (
                0 <= hourly_rate <= Decimal("99999999.99")
            ):
                return "Invalid hourly rate", 400

        password_hash = generate_password_hash(password)

        connection = None

        try:
            connection = get_connection()
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO Users (Email, PasswordHash, Role)
                OUTPUT INSERTED.UserID
                VALUES (?, ?, ?)
            """, (email, password_hash, role))

            user_id = cursor.fetchone()[0]

            if role == "Client":

                cursor.execute("""
                    INSERT INTO Clients
                    (UserID, ClientName, ClientType)
                    VALUES (?, ?, ?)
                """, (user_id, full_name, client_type))

            elif role == "Freelancer":

                cursor.execute("""
                    INSERT INTO Freelancers
                    (UserID, FullName, ProfileTitle, HourlyRate)
                    VALUES (?, ?, ?, ?)
                """, (
                    user_id,
                    full_name,
                    profile_title,
                    hourly_rate
                ))

            connection.commit()

            return redirect(url_for("auth.login"))

        except pyodbc.IntegrityError:

            if connection is not None:
                connection.rollback()

            return "Account already exists or invalid details.", 409

        except pyodbc.Error:

            if connection is not None:
                connection.rollback()

            return "Database operation failed.", 500

        finally:

            if connection is not None:
                connection.close()

    return render_template("register.html")



# LOGIN


@auth.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        try:
            connection = get_connection()

            try:
                cursor = connection.cursor()

                cursor.execute("""
                    SELECT UserID, PasswordHash, Role, IsActive
                    FROM Users
                    WHERE Email = ?
                """, (email,))

                user = cursor.fetchone()

            finally:
                connection.close()

        except pyodbc.Error:
            return "Database connection failed.", 500

        if not user or not user[3]:
            return "Invalid email or password.", 401

        if not check_password_hash(user[1], password):
            return "Invalid email or password.", 401

        session.clear()

        session.permanent = True
        session["user_id"] = user[0]
        session["role"] = user[2]

        if user[2] == "Admin":
            return redirect(url_for("auth.admin_dashboard"))

        elif user[2] == "Client":
            return redirect(url_for("auth.client_dashboard"))

        elif user[2] == "Freelancer":
            return redirect(url_for("auth.freelancer_dashboard"))

        session.clear()
        abort(403)

    return render_template("login.html")



# LOGOUT


@auth.route("/logout", methods=["POST"])
def logout():

    session.clear()

    return redirect(url_for("auth.login"))



# ADMIN DASHBOARD


@auth.route("/admin/dashboard")
@role_required("Admin")
def admin_dashboard():

    from admin_data import get_admin_stats

    try:
        stats = get_admin_stats()

        return render_template(
            "admin_dashboard.html",
            stats=stats
        )

    except pyodbc.Error:
        return "Unable to load dashboard statistics.", 500


# CLIENT DASHBOARD


@auth.route("/client/dashboard")
@role_required("Client")
def client_dashboard():

    return render_template("client_dashboard.html")



# FREELANCER DASHBOARD


@auth.route("/freelancer/dashboard")
@role_required("Freelancer")
def freelancer_dashboard():

    return render_template("freelancer_dashboard.html")
