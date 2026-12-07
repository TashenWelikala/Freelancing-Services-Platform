from decimal import Decimal, InvalidOperation

import pyodbc

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    abort
)

from auth import role_required
from db import get_connection


proposal_management = Blueprint(
    "proposal_management", __name__
)


# SUBMIT PROPOSAL

@proposal_management.route(
    "/projects/<int:project_id>/apply",
    methods=["GET", "POST"]
)
@role_required("Freelancer")
def submit_proposal(project_id):

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT FreelancerID
            FROM Freelancers
            WHERE UserID = ?
              AND Status = 'Active'
        """, (session["user_id"],))

        freelancer = cursor.fetchone()

        if not freelancer:
            abort(403)

        freelancer_id = freelancer.FreelancerID

        # CHECK PROJECT AVAILABILITY

        lock = (
            "WITH (UPDLOCK, HOLDLOCK)"
            if request.method == "POST"
            else ""
        )

        cursor.execute(f"""
            SELECT
                p.ProjectID,
                p.ProjectTitle,
                p.Description,
                p.Budget,
                p.Deadline,
                s.ServiceName
            FROM Projects p {lock}
            INNER JOIN Services s
                ON p.ServiceID = s.ServiceID
            INNER JOIN Clients c
                ON p.ClientID = c.ClientID
            INNER JOIN Users u
                ON c.UserID = u.UserID
            WHERE p.ProjectID = ?
              AND p.Status = 'Open'
              AND u.IsActive = 1
              AND p.Deadline >= CAST(SYSDATETIME() AS DATE)
        """, (project_id,))

        project = cursor.fetchone()

        if not project:
            abort(404)

        # CHECK EXISTING PROPOSALS

        cursor.execute("""
            SELECT ProposalID
            FROM Proposals
            WHERE ProjectID = ?
              AND FreelancerID = ?
        """, (project_id, freelancer_id))

        existing = cursor.fetchone()

        if existing:

            flash("You have already applied for this project.")

            return redirect(url_for(
                "proposal_management.my_proposals"
            ))

        # CREATE PROPOSAL

        if request.method == "POST":

            cover_letter = request.form.get(
                "cover_letter", ""
            ).strip()

            try:

                bid_amount = Decimal(
                    request.form.get("bid_amount", "")
                )

                delivery_days = int(
                    request.form.get("delivery_days", "")
                )

            except (ValueError, InvalidOperation):

                flash("Enter valid proposal details.")

                return redirect(url_for(
                    "proposal_management.submit_proposal",
                    project_id=project_id
                ))

            if (
                not bid_amount.is_finite()
                or not (0 < bid_amount <= Decimal("9999999999.99"))
                or not (1 <= delivery_days <= 3650)
                or not cover_letter
                or len(cover_letter) > 1000
            ):

                flash("Please check your proposal details.")

                return redirect(url_for(
                    "proposal_management.submit_proposal",
                    project_id=project_id
                ))

            cursor.execute("""
                INSERT INTO Proposals
                (
                    ProjectID,
                    FreelancerID,
                    BidAmount,
                    DeliveryDays,
                    CoverLetter,
                    ProposalStatus
                )
                VALUES (?, ?, ?, ?, ?, 'Pending')
            """, (
                project_id,
                freelancer_id,
                bid_amount,
                delivery_days,
                cover_letter
            ))

            connection.commit()

            flash("Proposal submitted successfully.")

            return redirect(url_for(
                "proposal_management.my_proposals"
            ))

        return render_template(
            "submit_proposal.html",
            project=project
        )

    except pyodbc.IntegrityError:

        if connection is not None:
            connection.rollback()

        flash("Duplicate proposal or invalid proposal details.")

        return redirect(url_for(
            "proposal_management.my_proposals"
        ))

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        return "Unable to submit proposal.", 500

    finally:

        if connection is not None:
            connection.close()


# VIEW FREELANCER'S OWN PROPOSALS

@proposal_management.route("/freelancer/proposals")
@role_required("Freelancer")
def my_proposals():

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                pr.ProposalID,
                p.ProjectTitle,
                p.Budget,
                pr.BidAmount,
                pr.DeliveryDays,
                pr.CoverLetter,
                pr.ProposalDate,
                pr.ProposalStatus
            FROM Proposals pr
            INNER JOIN Projects p
                ON pr.ProjectID = p.ProjectID
            INNER JOIN Freelancers f
                ON pr.FreelancerID = f.FreelancerID
            WHERE f.UserID = ?
            ORDER BY pr.ProposalDate DESC
        """, (session["user_id"],))

        proposals = cursor.fetchall()

        return render_template(
            "freelancer_proposals.html",
            proposals=proposals
        )

    except pyodbc.Error:

        return "Unable to load proposals.", 500

    finally:

        if connection is not None:
            connection.close()