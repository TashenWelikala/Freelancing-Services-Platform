import pyodbc

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    abort,
    current_app
)

from auth import role_required
from db import get_connection


client_management = Blueprint(
    "client_management", __name__
)


@client_management.route(
    "/client/profile",
    methods=["GET", "POST"]
)
@role_required("Client")
def profile():

    connection = None
    user_id = session["user_id"]

    try:

        connection = get_connection()
        cursor = connection.cursor()

        # RETRIEVE CLIENT PROFILE

        cursor.execute("""
            SELECT
                c.ClientID,
                c.ClientName,
                c.Phone,
                c.ClientType,
                c.CreatedDate,
                u.Email

            FROM Clients c

            INNER JOIN Users u
                ON c.UserID = u.UserID

            WHERE c.UserID = ?

        """, (user_id,))

        client = cursor.fetchone()

        if not client:
            abort(404)

        client_id = client.ClientID

        # UPDATE CLIENT PROFILE

        if request.method == "POST":

            name = request.form.get(
                "client_name", ""
            ).strip()

            phone = request.form.get(
                "phone", ""
            ).strip()

            client_type = request.form.get(
                "client_type", ""
            )

            if (
                not name
                or len(name) > 100
                or len(phone) > 20
                or client_type not in (
                    "Individual",
                    "Organization"
                )
            ):

                flash("Please enter valid profile information.")

                return redirect(url_for(
                    "client_management.profile"
                ))

            cursor.execute("""
                UPDATE Clients

                SET ClientName = ?,
                    Phone = ?,
                    ClientType = ?

                WHERE ClientID = ?
                  AND UserID = ?

            """, (
                name,
                phone or None,
                client_type,
                client_id,
                user_id
            ))

            connection.commit()

            flash("Profile updated successfully.")

            return redirect(url_for(
                "client_management.profile"
            ))

        # PROJECT STATISTICS

        cursor.execute("""
            SELECT

                COUNT(*) AS TotalProjects,

                COUNT(CASE
                    WHEN Status = 'Open'
                    THEN 1
                END) AS OpenProjects,

                COUNT(CASE
                    WHEN Status IN (
                        'Assigned',
                        'In Progress'
                    )
                    THEN 1
                END) AS ActiveProjects,

                COUNT(CASE
                    WHEN Status = 'Completed'
                    THEN 1
                END) AS CompletedProjects,

                COUNT(CASE
                    WHEN Status = 'Cancelled'
                    THEN 1
                END) AS CancelledProjects

            FROM Projects

            WHERE ClientID = ?

        """, (client_id,))

        statistics = cursor.fetchone()

        # COMPLETED PAYMENT TOTAL

        cursor.execute("""
            SELECT
                COALESCE(SUM(pay.Amount), 0)
                    AS TotalSpent

            FROM Payments pay

            INNER JOIN Assignments a
                ON pay.AssignmentID = a.AssignmentID

            INNER JOIN Proposals pr
                ON a.ProposalID = pr.ProposalID

            INNER JOIN Projects p
                ON pr.ProjectID = p.ProjectID

            WHERE p.ClientID = ?
              AND pay.PaymentStatus = 'Completed'

        """, (client_id,))

        payment = cursor.fetchone()

        return render_template(
            "client_profile.html",
            client=client,
            statistics=statistics,
            total_spent=payment.TotalSpent
        )

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        current_app.logger.exception(
            "Client profile operation failed."
        )

        return "Unable to process client profile.", 500

    finally:

        if connection is not None:
            connection.close()