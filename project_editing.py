from datetime import date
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
    abort,
    current_app
)

from auth import role_required
from db import get_connection


project_editing = Blueprint(
    "project_editing", __name__
)


# ==========================================
# VIEW CLIENT PROJECTS
# ==========================================

@project_editing.route("/client/manage-projects")
@role_required("Client")
def manage_projects():

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                p.ProjectID,
                p.ProjectTitle,
                p.Description,
                p.ServiceName,
                p.Budget,
                p.PostedDate,
                p.Deadline,
                p.Status,
                p.TotalProposals,
                p.AcceptedProposals,
                p.RequiredSkills

            FROM dbo.vw_ProjectOverview p

            INNER JOIN Clients c
                ON p.ClientID = c.ClientID

            WHERE c.UserID = ?

            ORDER BY p.PostedDate DESC,
                     p.ProjectID DESC

        """, (session["user_id"],))

        projects = cursor.fetchall()

        return render_template(
            "manage_projects.html",
            projects=projects,
            today=date.today().isoformat()
        )

    except pyodbc.Error:

        current_app.logger.exception(
            "Unable to load client projects."
        )

        return "Unable to load projects.", 500

    finally:

        if connection is not None:
            connection.close()


# ==========================================
# EDIT OR CANCEL PROJECT
# ==========================================

@project_editing.route(
    "/client/manage-projects/<int:project_id>",
    methods=["POST"]
)
@role_required("Client")
def update_project(project_id):

    action = request.form.get("action")

    if action not in ("edit", "cancel"):
        abort(400)

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        # CHECK PROJECT OWNERSHIP

        cursor.execute("""
            SELECT
                p.ProjectID,
                p.Status,
                p.PostedDate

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

            flash("Only open projects can be modified.")

            return redirect(url_for(
                "project_editing.manage_projects"
            ))

        # CHECK PROPOSAL AND ASSIGNMENT RECORDS

        cursor.execute("""
            SELECT
                COUNT(*) AS TotalProposals,

                COUNT(CASE
                    WHEN pr.ProposalStatus = 'Accepted'
                    THEN 1
                END) AS AcceptedProposals,

                COUNT(a.AssignmentID)
                    AS TotalAssignments

            FROM Proposals pr

            LEFT JOIN Assignments a
                ON pr.ProposalID = a.ProposalID

            WHERE pr.ProjectID = ?

        """, (project_id,))

        statistics = cursor.fetchone()

        if (
            statistics.AcceptedProposals > 0
            or statistics.TotalAssignments > 0
        ):

            flash("This project already has an accepted proposal or assignment.")

            return redirect(url_for(
                "project_editing.manage_projects"
            ))

        # ==================================
        # EDIT PROJECT
        # ==================================

        if action == "edit":

            if statistics.TotalProposals > 0:

                flash(
                    "Projects with existing proposals cannot be edited."
                )

                return redirect(url_for(
                    "project_editing.manage_projects"
                ))

            title = request.form.get(
                "project_title", ""
            ).strip()

            description = request.form.get(
                "description", ""
            ).strip()

            budget = Decimal(
                request.form.get("budget", "")
            )

            deadline = date.fromisoformat(
                request.form.get("deadline", "")
            )

            if (
                not title
                or len(title) > 150
                or not description
                or len(description) > 2000
                or not budget.is_finite()
                or budget <= 0
                or budget > Decimal("9999999999.99")
                or budget != budget.quantize(
                    Decimal("0.01")
                )
                or deadline < date.today()
                or deadline < project.PostedDate.date()
            ):

                raise ValueError

            cursor.execute("""
                UPDATE Projects

                SET ProjectTitle = ?,
                    Description = ?,
                    Budget = ?,
                    Deadline = ?

                WHERE ProjectID = ?
                  AND Status = 'Open'

            """, (
                title,
                description,
                budget,
                deadline,
                project_id
            ))

            connection.commit()

            flash("Project updated successfully.")

        # ==================================
        # CANCEL PROJECT
        # ==================================

        elif action == "cancel":

            # Reject all pending proposals

            cursor.execute("""
                UPDATE Proposals

                SET ProposalStatus = 'Rejected'

                WHERE ProjectID = ?
                  AND ProposalStatus = 'Pending'

            """, (project_id,))

            # Cancel project without deleting records

            cursor.execute("""
                UPDATE Projects

                SET Status = 'Cancelled'

                WHERE ProjectID = ?
                  AND Status = 'Open'

            """, (project_id,))

            connection.commit()

            flash(
                "Project cancelled successfully. "
                "Pending proposals have been rejected."
            )

        return redirect(url_for(
            "project_editing.manage_projects"
        ))

    except (ValueError, InvalidOperation):

        if connection is not None:
            connection.rollback()

        flash("Please enter valid project information.")

        return redirect(url_for(
            "project_editing.manage_projects"
        ))

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        current_app.logger.exception(
            "Project update failed."
        )

        flash("Unable to modify the project.")

        return redirect(url_for(
            "project_editing.manage_projects"
        ))

    finally:

        if connection is not None:
            connection.close()