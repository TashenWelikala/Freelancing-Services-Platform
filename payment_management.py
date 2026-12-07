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


payment_management = Blueprint(
    "payment_management", __name__
)


PAYMENT_METHODS = (
    "Bank Transfer",
    "Credit Card",
    "Debit Card",
    "Cash"
)


# VIEW PAYMENTS

@payment_management.route("/payments")
@role_required("Client", "Freelancer")
def payments():

    connection = None

    role = session["role"]
    user_id = session["user_id"]

    try:

        connection = get_connection()
        cursor = connection.cursor()

        query = """
            SELECT
                a.AssignmentID,
                p.ProjectTitle,
                c.ClientName,
                f.FullName AS FreelancerName,
                pr.BidAmount,
                pay.PaymentID,
                pay.Amount,
                pay.PaymentMethod,
                pay.PaymentDate,
                pay.PaymentStatus

            FROM Assignments a

            INNER JOIN Proposals pr
                ON a.ProposalID = pr.ProposalID

            INNER JOIN Projects p
                ON pr.ProjectID = p.ProjectID

            INNER JOIN Clients c
                ON p.ClientID = c.ClientID

            INNER JOIN Freelancers f
                ON pr.FreelancerID = f.FreelancerID

            LEFT JOIN Payments pay
                ON a.AssignmentID = pay.AssignmentID

            WHERE a.AssignmentStatus = 'Completed'
              AND p.Status = 'Completed'
              AND pr.ProposalStatus = 'Accepted'
        """

        if role == "Client":

            query += " AND c.UserID = ?"

        else:

            query += " AND f.UserID = ?"

        query += " ORDER BY a.AssignmentID DESC"

        cursor.execute(query, (user_id,))

        records = cursor.fetchall()

        # CALCULATE TOTAL PAYMENTS

        if role == "Freelancer":

            cursor.execute("""
                SELECT
                    dbo.fn_FreelancerTotalEarnings(
                        FreelancerID
                    ) AS TotalEarnings

                FROM Freelancers

                WHERE UserID = ?

            """, (user_id,))

            result = cursor.fetchone()

            total_paid = (
                result.TotalEarnings if result else 0
            )

        else:

            total_paid = sum(
                record.Amount
                for record in records
                if record.PaymentStatus == "Completed"
            )

        total_unpaid = sum(
            record.BidAmount
            for record in records
            if record.PaymentID is None
        )

        return render_template(
            "payments.html",
            payments=records,
            role=role,
            total_paid=total_paid,
            total_unpaid=total_unpaid,
            payment_methods=PAYMENT_METHODS
        )

    except pyodbc.Error:

        current_app.logger.exception(
            "Unable to load payments."
        )

        return "Unable to load payments.", 500

    finally:

        if connection is not None:
            connection.close()


# RECORD PAYMENT USING STORED PROCEDURE

@payment_management.route(
    "/payments/<int:assignment_id>/record",
    methods=["POST"]
)
@role_required("Client")
def record_payment(assignment_id):

    payment_method = request.form.get(
        "payment_method", ""
    )

    if payment_method not in PAYMENT_METHODS:
        abort(400)

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            EXEC dbo.sp_RecordPayment
                @AssignmentID = ?,
                @UserID = ?,
                @PaymentMethod = ?
        """, (
            assignment_id,
            session["user_id"],
            payment_method
        ))

        connection.commit()

        flash(
            "Demonstration payment recorded successfully."
        )

        return redirect(url_for(
            "payment_management.payments"
        ))

    except pyodbc.Error as error:

        if connection is not None:
            connection.rollback()

        error_text = str(error)

        messages = {
            52004: "Invalid payment method.",
            52005: "Assignment is incomplete or access is denied.",
            52006: "A payment has already been recorded.",
            51001: "Payment requires a completed assignment.",
            51002: "Payment amount must match the accepted proposal."
        }

        for code, message in messages.items():

            if f"({code})" in error_text:

                flash(message)

                return redirect(url_for(
                    "payment_management.payments"
                ))

        current_app.logger.exception(
            "Payment operation failed."
        )

        flash("Unable to record payment.")

        return redirect(url_for(
            "payment_management.payments"
        ))

    finally:

        if connection is not None:
            connection.close()