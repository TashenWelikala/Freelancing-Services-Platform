import pyodbc

from flask import (
    render_template,
    request,
    current_app,
    abort
)

from db import get_connection


PROJECT_STATUSES = (
    "Open",
    "Assigned",
    "In Progress",
    "Completed",
    "Cancelled"
)


def load_admin_projects():

    connection = None

    search = request.args.get("search", "").strip()
    status = request.args.get("status", "")

    project_id = request.args.get(
        "project_id", type=int
    )

    if status and status not in PROJECT_STATUSES:
        abort(400)

    try:

        connection = get_connection()
        cursor = connection.cursor()

        # PROJECT STATISTICS

        cursor.execute("""
            SELECT
                COUNT(*) AS TotalProjects,

                COUNT(CASE
                    WHEN Status = 'Open' THEN 1
                END) AS OpenProjects,

                COUNT(CASE
                    WHEN Status IN ('Assigned', 'In Progress')
                    THEN 1
                END) AS ActiveProjects,

                COUNT(CASE
                    WHEN Status = 'Completed' THEN 1
                END) AS CompletedProjects,

                COUNT(CASE
                    WHEN Status = 'Cancelled' THEN 1
                END) AS CancelledProjects

            FROM dbo.vw_ProjectOverview
        """)

        summary = cursor.fetchone()

        # PROJECT LIST

        query = """
            SELECT
                ProjectID,
                ProjectTitle,
                ClientName,
                ServiceName,
                Budget,
                PostedDate,
                Deadline,
                Status,
                TotalProposals

            FROM dbo.vw_ProjectOverview

            WHERE
            (
                ProjectTitle LIKE ?
                OR ClientName LIKE ?
                OR ServiceName LIKE ?
            )
        """

        search_value = "%" + search + "%"

        parameters = [
            search_value,
            search_value,
            search_value
        ]

        if status:

            query += " AND Status = ?"
            parameters.append(status)

        query += " ORDER BY PostedDate DESC, ProjectID DESC"

        cursor.execute(query, tuple(parameters))

        projects = cursor.fetchall()

        # SELECTED PROJECT

        selected_project = None
        proposals = []

        if project_id is not None:

            cursor.execute("""
                SELECT *
                FROM dbo.vw_ProjectOverview
                WHERE ProjectID = ?
            """, (project_id,))

            selected_project = cursor.fetchone()

            if not selected_project:
                abort(404)

            # PROPOSALS, ASSIGNMENTS AND PAYMENTS

            cursor.execute("""
                SELECT
                    pr.ProposalID,
                    f.FullName AS FreelancerName,
                    f.ProfileTitle,

                    pr.BidAmount,
                    pr.DeliveryDays,
                    pr.CoverLetter,
                    pr.ProposalDate,
                    pr.ProposalStatus,

                    a.AssignmentID,
                    a.AssignmentStatus,
                    a.StartDate,
                    a.EndDate,

                    payment_stats.TotalPaid,
                    payment_stats.PaymentCount

                FROM Proposals pr

                INNER JOIN Freelancers f
                    ON pr.FreelancerID = f.FreelancerID

                LEFT JOIN Assignments a
                    ON pr.ProposalID = a.ProposalID

                OUTER APPLY
                (
                    SELECT
                        COALESCE(SUM(pay.Amount), 0)
                            AS TotalPaid,

                        COUNT(*) AS PaymentCount

                    FROM Payments pay

                    WHERE pay.AssignmentID = a.AssignmentID
                      AND pay.PaymentStatus = 'Completed'

                ) payment_stats

                WHERE pr.ProjectID = ?

                ORDER BY pr.ProposalDate DESC

            """, (project_id,))

            proposals = cursor.fetchall()

        return render_template(
            "admin_projects.html",
            summary=summary,
            projects=projects,
            selected_project=selected_project,
            proposals=proposals,
            search=search,
            status=status,
            statuses=PROJECT_STATUSES
        )

    except pyodbc.Error:

        current_app.logger.exception(
            "Unable to load admin projects."
        )

        return "Unable to load projects.", 500

    finally:

        if connection is not None:
            connection.close()