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


assignment_management = Blueprint(
    "assignment_management", __name__
)



# VIEW ASSIGNMENTS


@assignment_management.route("/assignments")
@role_required("Client", "Freelancer")
def assignments():

    connection = None
    role = session["role"]
    user_id = session["user_id"]

    try:

        connection = get_connection()
        cursor = connection.cursor()

        query = """
            SELECT
                a.AssignmentID,
                a.StartDate,
                a.EndDate,
                a.AssignmentStatus,
                p.ProjectID,
                p.ProjectTitle,
                p.Description,
                p.Deadline,
                p.Status AS ProjectStatus,
                pr.BidAmount,
                pr.DeliveryDays,
                c.ClientName,
                f.FullName AS FreelancerName,
                f.ProfileTitle,
                s.ServiceName

            FROM Assignments a

            INNER JOIN Proposals pr
                ON a.ProposalID = pr.ProposalID

            INNER JOIN Projects p
                ON pr.ProjectID = p.ProjectID

            INNER JOIN Clients c
                ON p.ClientID = c.ClientID

            INNER JOIN Freelancers f
                ON pr.FreelancerID = f.FreelancerID

            INNER JOIN Services s
                ON p.ServiceID = s.ServiceID
        """

        if role == "Client":

            query += " WHERE c.UserID = ?"

        else:

            query += " WHERE f.UserID = ?"

        query += " ORDER BY a.AssignmentID DESC"

        cursor.execute(query, (user_id,))

        records = cursor.fetchall()

        return render_template(
            "assignments.html",
            assignments=records,
            role=role
        )

    except pyodbc.Error:

        return "Unable to load assignments.", 500

    finally:

        if connection is not None:
            connection.close()



# UPDATE ASSIGNMENT STATUS


@assignment_management.route(
    "/assignments/<int:assignment_id>/status",
    methods=["POST"]
)
@role_required("Client", "Freelancer")
def update_status(assignment_id):

    action = request.form.get("action")
    role = session["role"]
    user_id = session["user_id"]

    if action not in ("start", "complete"):
        abort(400)

    if action == "start" and role != "Freelancer":
        abort(403)

    if action == "complete" and role != "Client":
        abort(403)

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        query = """
            SELECT
                a.AssignmentID,
                a.AssignmentStatus,
                p.ProjectID,
                p.Status AS ProjectStatus,
                pr.ProposalStatus,
                f.Status AS FreelancerStatus

            FROM Assignments a WITH (UPDLOCK, HOLDLOCK)

            INNER JOIN Proposals pr
                ON a.ProposalID = pr.ProposalID

            INNER JOIN Projects p WITH (UPDLOCK, HOLDLOCK)
                ON pr.ProjectID = p.ProjectID

            INNER JOIN Clients c
                ON p.ClientID = c.ClientID

            INNER JOIN Freelancers f
                ON pr.FreelancerID = f.FreelancerID

            WHERE a.AssignmentID = ?
        """

        if role == "Client":

            query += " AND c.UserID = ?"

        else:

            query += " AND f.UserID = ?"

        cursor.execute(
            query,
            (assignment_id, user_id)
        )

        assignment = cursor.fetchone()

        if not assignment:
            abort(404)

        if assignment.ProposalStatus != "Accepted":

            flash("This assignment is not valid.")

            return redirect(url_for(
                "assignment_management.assignments"
            ))

        # START PROJECT

        if action == "start":

            if (
                assignment.AssignmentStatus != "Assigned"
                or assignment.ProjectStatus != "Assigned"
                or assignment.FreelancerStatus != "Active"
            ):

                flash("This project cannot be started.")

                return redirect(url_for(
                    "assignment_management.assignments"
                ))

            cursor.execute("""
                UPDATE Assignments
                SET AssignmentStatus = 'In Progress'
                WHERE AssignmentID = ?
            """, (assignment_id,))

            cursor.execute("""
                UPDATE Projects
                SET Status = 'In Progress'
                WHERE ProjectID = ?
            """, (assignment.ProjectID,))

            message = "Project started successfully."

        # COMPLETE PROJECT

        elif action == "complete":

            if (
                assignment.AssignmentStatus != "In Progress"
                or assignment.ProjectStatus != "In Progress"
            ):

                flash("This project cannot be completed yet.")

                return redirect(url_for(
                    "assignment_management.assignments"
                ))

            cursor.execute("""
                UPDATE Assignments
                SET AssignmentStatus = 'Completed',
                    EndDate = CAST(SYSDATETIME() AS DATE)
                WHERE AssignmentID = ?
            """, (assignment_id,))

            cursor.execute("""
                UPDATE Projects
                SET Status = 'Completed'
                WHERE ProjectID = ?
            """, (assignment.ProjectID,))

            message = "Project completed successfully."

        connection.commit()

        flash(message)

        return redirect(url_for(
            "assignment_management.assignments"
        ))

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        return "Unable to update assignment.", 500

    finally:

        if connection is not None:
            connection.close()