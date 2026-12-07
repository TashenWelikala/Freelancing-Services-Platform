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
    abort
)

from auth import role_required
from db import get_connection


project_management = Blueprint(
    "project_management", __name__
)


# ==========================================
# CLIENT PROJECT MANAGEMENT
# ==========================================

@project_management.route(
    "/client/projects",
    methods=["GET", "POST"]
)
@role_required("Client")
def client_projects():

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT ClientID
            FROM Clients
            WHERE UserID = ?
        """, (session["user_id"],))

        client = cursor.fetchone()

        if not client:
            abort(403)

        client_id = client.ClientID

        # CREATE PROJECT

        if request.method == "POST":

            title = request.form.get(
                "title", ""
            ).strip()

            description = request.form.get(
                "description", ""
            ).strip()

            service_id = request.form.get(
                "service_id", type=int
            )

            required_level = request.form.get(
                "required_level", ""
            )

            try:

                budget = Decimal(
                    request.form.get("budget", "")
                )

                deadline = date.fromisoformat(
                    request.form.get("deadline", "")
                )

                skill_ids = set(
                    int(value)
                    for value in request.form.getlist("skill_ids")
                )

            except (ValueError, InvalidOperation):

                flash("Enter valid project details.")

                return redirect(url_for(
                    "project_management.client_projects"
                ))

            if (
                not title
                or len(title) > 150
                or not description
                or len(description) > 2000
                or not service_id
                or not budget.is_finite()
                or not (0 < budget <= Decimal("9999999999.99"))
                or deadline < date.today()
                or not skill_ids
                or any(skill_id <= 0 for skill_id in skill_ids)
                or required_level not in (
                    "Beginner",
                    "Intermediate",
                    "Advanced",
                    "Expert"
                )
            ):

                flash("Please check all project details.")

                return redirect(url_for(
                    "project_management.client_projects"
                ))

            cursor.execute("""
                INSERT INTO Projects
                (
                    ClientID,
                    ServiceID,
                    ProjectTitle,
                    Description,
                    Budget,
                    Deadline,
                    Status
                )
                OUTPUT INSERTED.ProjectID
                VALUES (?, ?, ?, ?, ?, ?, 'Open')
            """, (
                client_id,
                service_id,
                title,
                description,
                budget,
                deadline
            ))

            project_id = cursor.fetchone()[0]

            # INSERT PROJECT SKILL REQUIREMENTS

            for skill_id in skill_ids:

                cursor.execute("""
                    INSERT INTO ProjectRequirements
                    (ProjectID, SkillID, RequiredLevel)
                    VALUES (?, ?, ?)
                """, (
                    project_id,
                    skill_id,
                    required_level
                ))

            connection.commit()

            flash("Project published successfully.")

            return redirect(url_for(
                "project_management.client_projects"
            ))

        # LOAD SERVICES

        cursor.execute("""
            SELECT ServiceID, ServiceName
            FROM Services
            ORDER BY ServiceName
        """)

        services = cursor.fetchall()

        # LOAD SKILLS

        cursor.execute("""
            SELECT SkillID, SkillName
            FROM Skills
            ORDER BY SkillName
        """)

        skills = cursor.fetchall()

        # LOAD CLIENT'S OWN PROJECTS

        cursor.execute("""
            SELECT
                p.ProjectID,
                p.ProjectTitle,
                p.Description,
                p.Budget,
                p.Deadline,
                p.Status,
                s.ServiceName
            FROM Projects p
            INNER JOIN Services s
                ON p.ServiceID = s.ServiceID
            WHERE p.ClientID = ?
            ORDER BY p.PostedDate DESC
        """, (client_id,))

        projects = cursor.fetchall()

        return render_template(
            "client_projects.html",
            projects=projects,
            services=services,
            skills=skills,
            today=date.today().isoformat()
        )

    except pyodbc.IntegrityError:

        if connection is not None:
            connection.rollback()

        if request.method == "POST":

            flash("Invalid service, skill or project details.")

            return redirect(url_for(
                "project_management.client_projects"
            ))

        return "Unable to load projects.", 500

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        return "Database operation failed.", 500

    finally:

        if connection is not None:
            connection.close()


# ==========================================
# PUBLIC PROJECT LISTINGS
# ==========================================

def browse_projects():

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        search = request.args.get(
            "search", ""
        ).strip()

        search_value = "%" + search + "%"

        cursor.execute("""
            SELECT
                p.ProjectID,
                p.ProjectTitle,
                p.Description,
                p.Budget,
                p.Deadline,
                p.Status,
                s.ServiceName,

                (
                    SELECT STRING_AGG(
                        CAST(sk.SkillName AS NVARCHAR(MAX)),
                        ', '
                    )
                    FROM ProjectRequirements pr
                    INNER JOIN Skills sk
                        ON pr.SkillID = sk.SkillID
                    WHERE pr.ProjectID = p.ProjectID
                ) AS RequiredSkills

            FROM Projects p

            INNER JOIN Services s
                ON p.ServiceID = s.ServiceID

            INNER JOIN Clients c
                ON p.ClientID = c.ClientID

            INNER JOIN Users u
                ON c.UserID = u.UserID

            WHERE p.Status = 'Open'
              AND u.IsActive = 1
              AND p.Deadline >= CAST(SYSDATETIME() AS DATE)
              AND (
                  p.ProjectTitle LIKE ?
                  OR p.Description LIKE ?
                  OR s.ServiceName LIKE ?
              )

            ORDER BY p.PostedDate DESC

        """, (
            search_value,
            search_value,
            search_value
        ))

        projects = cursor.fetchall()

        return render_template(
            "projects.html",
            projects=projects,
            search=search
        )

    except pyodbc.Error:

        return "Unable to load projects.", 500

    finally:

        if connection is not None:
            connection.close()