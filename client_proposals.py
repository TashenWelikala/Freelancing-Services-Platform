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


client_proposals = Blueprint(
    "client_proposals", __name__
)


# VIEW RECEIVED PROPOSALS

@client_proposals.route("/client/proposals")
@role_required("Client")
def received_proposals():

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                pr.ProposalID,
                p.ProjectID,
                p.ProjectTitle,
                p.Budget,
                p.Status AS ProjectStatus,
                f.FullName,
                f.ProfileTitle,
                pr.BidAmount,
                pr.DeliveryDays,
                pr.CoverLetter,
                pr.ProposalDate,
                pr.ProposalStatus,

                CASE
                    WHEN p.Deadline >= CAST(SYSDATETIME() AS DATE)
                     AND f.Status = 'Active'
                     AND u.IsActive = 1
                    THEN 1
                    ELSE 0
                END AS CanAccept

            FROM Proposals pr

            INNER JOIN Projects p
                ON pr.ProjectID = p.ProjectID

            INNER JOIN Clients c
                ON p.ClientID = c.ClientID

            INNER JOIN Freelancers f
                ON pr.FreelancerID = f.FreelancerID

            INNER JOIN Users u
                ON f.UserID = u.UserID

            WHERE c.UserID = ?

            ORDER BY pr.ProposalDate DESC

        """, (session["user_id"],))

        proposals = cursor.fetchall()

        return render_template(
            "client_proposals.html",
            proposals=proposals
        )

    except pyodbc.Error:

        return "Unable to load proposals.", 500

    finally:

        if connection is not None:
            connection.close()


# ACCEPT OR REJECT PROPOSALS

@client_proposals.route(
    "/client/projects/<int:project_id>/proposals/<int:proposal_id>",
    methods=["POST"]
)
@role_required("Client")
def update_proposal(project_id, proposal_id):

    action = request.form.get("action")

    if action not in ("accept", "reject"):
        abort(400)

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        # ACCEPT USING STORED PROCEDURE

        if action == "accept":

            cursor.execute("""
                EXEC dbo.sp_AcceptProposal
                    @ProjectID = ?,
                    @ProposalID = ?,
                    @UserID = ?
            """, (
                project_id,
                proposal_id,
                session["user_id"]
            ))

            connection.commit()

            flash(
                "Proposal accepted and assignment created successfully."
            )

        # REJECT PROPOSAL

        elif action == "reject":

            cursor.execute("""
                SELECT p.ProjectID, p.Status

                FROM Projects p WITH (UPDLOCK, HOLDLOCK)

                INNER JOIN Clients c
                    ON p.ClientID = c.ClientID

                WHERE p.ProjectID = ?
                  AND c.UserID = ?

            """, (
                project_id,
                session["user_id"]
            ))

            project = cursor.fetchone()

            if not project:
                abort(404)

            if project.Status != "Open":

                flash("This project is no longer open.")

                return redirect(url_for(
                    "client_proposals.received_proposals"
                ))

            cursor.execute("""
                SELECT ProposalID, ProposalStatus
                FROM Proposals WITH (UPDLOCK, HOLDLOCK)
                WHERE ProposalID = ?
                  AND ProjectID = ?
            """, (
                proposal_id,
                project_id
            ))

            proposal = cursor.fetchone()

            if not proposal:
                abort(404)

            if proposal.ProposalStatus != "Pending":

                flash("This proposal has already been processed.")

                return redirect(url_for(
                    "client_proposals.received_proposals"
                ))

            cursor.execute("""
                UPDATE Proposals
                SET ProposalStatus = 'Rejected'
                WHERE ProposalID = ?
                  AND ProjectID = ?
                  AND ProposalStatus = 'Pending'
            """, (
                proposal_id,
                project_id
            ))

            connection.commit()

            flash("Proposal rejected successfully.")

        return redirect(url_for(
            "client_proposals.received_proposals"
        ))

    except pyodbc.Error as error:

        if connection is not None:
            connection.rollback()

        error_text = str(error)

        messages = {
            52001: "Project is unavailable or access is denied.",
            52002: "Proposal is invalid or unavailable.",
            52003: "This project already has an assignment."
        }

        for code, message in messages.items():

            if f"({code})" in error_text:

                flash(message)

                return redirect(url_for(
                    "client_proposals.received_proposals"
                ))

        current_app.logger.exception(
            "Proposal operation failed."
        )

        flash("Unable to process proposal.")

        return redirect(url_for(
            "client_proposals.received_proposals"
        ))

    finally:

        if connection is not None:
            connection.close()