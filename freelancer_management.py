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


freelancer_management = Blueprint(
    "freelancer_management", __name__
)


# VALIDATE PRICING

def valid_rate(value):

    rate = Decimal(value)

    if not rate.is_finite():
        raise ValueError

    if not (0 <= rate <= Decimal("99999999.99")):
        raise ValueError

    return rate


# PUBLIC FREELANCER DIRECTORY

def browse_freelancers():

    connection = None

    search = request.args.get("search", "").strip()
    search_value = "%" + search + "%"

    try:

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                f.FreelancerID,
                f.FullName,
                f.ProfileTitle,
                f.Bio,
                f.HourlyRate,

                (
                    SELECT STRING_AGG(
                        CAST(s.SkillName AS NVARCHAR(MAX)),
                        ', '
                    )
                    FROM FreelancerSkills fs
                    INNER JOIN Skills s
                        ON fs.SkillID = s.SkillID
                    WHERE fs.FreelancerID = f.FreelancerID
                ) AS SkillList,

                (
                    SELECT STRING_AGG(
                        CAST(s.ServiceName AS NVARCHAR(MAX)),
                        ', '
                    )
                    FROM FreelancerServices fs
                    INNER JOIN Services s
                        ON fs.ServiceID = s.ServiceID
                    WHERE fs.FreelancerID = f.FreelancerID
                      AND fs.AvailabilityStatus = 'Available'
                ) AS ServiceList

            FROM Freelancers f

            INNER JOIN Users u
                ON f.UserID = u.UserID

            WHERE u.IsActive = 1
              AND f.Status = 'Active'
              AND (
                  f.FullName LIKE ?
                  OR f.ProfileTitle LIKE ?
                  OR EXISTS (
                      SELECT 1
                      FROM FreelancerSkills fs
                      INNER JOIN Skills s
                          ON fs.SkillID = s.SkillID
                      WHERE fs.FreelancerID = f.FreelancerID
                        AND s.SkillName LIKE ?
                  )
              )

            ORDER BY f.FullName

        """, (
            search_value,
            search_value,
            search_value
        ))

        freelancers = cursor.fetchall()

        return render_template(
            "freelancers.html",
            freelancers=freelancers,
            search=search
        )

    except pyodbc.Error:

        return "Unable to load freelancers.", 500

    finally:

        if connection is not None:
            connection.close()


# FREELANCER PROFILE MANAGEMENT

@freelancer_management.route(
    "/freelancer/profile",
    methods=["GET", "POST"]
)
@role_required("Freelancer")
def profile():

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        lock = (
            "WITH (UPDLOCK, HOLDLOCK)"
            if request.method == "POST"
            else ""
        )

        cursor.execute(f"""
            SELECT
                FreelancerID,
                FullName,
                Phone,
                ProfileTitle,
                Bio,
                HourlyRate
            FROM Freelancers {lock}
            WHERE UserID = ?
        """, (session["user_id"],))

        freelancer = cursor.fetchone()

        if not freelancer:
            abort(404)

        freelancer_id = freelancer.FreelancerID

        # PROCESS PROFILE UPDATES

        if request.method == "POST":

            action = request.form.get("action")

            # UPDATE PERSONAL DETAILS

            if action == "save_profile":

                name = request.form.get(
                    "full_name", ""
                ).strip()

                phone = request.form.get(
                    "phone", ""
                ).strip()

                title = request.form.get(
                    "profile_title", ""
                ).strip()

                bio = request.form.get(
                    "bio", ""
                ).strip()

                rate = valid_rate(
                    request.form.get("hourly_rate", "")
                )

                if (
                    not name
                    or len(name) > 100
                    or len(phone) > 20
                    or not title
                    or len(title) > 150
                    or len(bio) > 1000
                ):
                    raise ValueError

                cursor.execute("""
                    UPDATE Freelancers
                    SET FullName = ?,
                        Phone = ?,
                        ProfileTitle = ?,
                        Bio = ?,
                        HourlyRate = ?
                    WHERE FreelancerID = ?
                """, (
                    name,
                    phone or None,
                    title,
                    bio,
                    rate,
                    freelancer_id
                ))

                message = "Profile updated successfully."

            # ADD OR UPDATE SKILL

            elif action == "save_skill":

                skill_id = int(
                    request.form.get("skill_id", "")
                )

                level = request.form.get("level", "")

                experience = int(
                    request.form.get("experience", "")
                )

                if (
                    skill_id <= 0
                    or level not in (
                        "Beginner",
                        "Intermediate",
                        "Advanced",
                        "Expert"
                    )
                    or not (0 <= experience <= 80)
                ):
                    raise ValueError

                cursor.execute("""
                    SELECT SkillID
                    FROM FreelancerSkills
                    WHERE FreelancerID = ?
                      AND SkillID = ?
                """, (freelancer_id, skill_id))

                if cursor.fetchone():

                    cursor.execute("""
                        UPDATE FreelancerSkills
                        SET ProficiencyLevel = ?,
                            YearsOfExperience = ?
                        WHERE FreelancerID = ?
                          AND SkillID = ?
                    """, (
                        level,
                        experience,
                        freelancer_id,
                        skill_id
                    ))

                else:

                    cursor.execute("""
                        INSERT INTO FreelancerSkills
                        (
                            FreelancerID,
                            SkillID,
                            ProficiencyLevel,
                            YearsOfExperience
                        )
                        VALUES (?, ?, ?, ?)
                    """, (
                        freelancer_id,
                        skill_id,
                        level,
                        experience
                    ))

                message = "Skill saved successfully."

            # REMOVE SKILL

            elif action == "remove_skill":

                skill_id = int(
                    request.form.get("skill_id", "")
                )

                cursor.execute("""
                    DELETE FROM FreelancerSkills
                    WHERE FreelancerID = ?
                      AND SkillID = ?
                """, (freelancer_id, skill_id))

                message = "Skill removed."

            # ADD OR UPDATE SERVICE

            elif action == "save_service":

                service_id = int(
                    request.form.get("service_id", "")
                )

                rate = valid_rate(
                    request.form.get("service_rate", "")
                )

                availability = request.form.get(
                    "availability", ""
                )

                if (
                    service_id <= 0
                    or availability not in (
                        "Available", "Unavailable"
                    )
                ):
                    raise ValueError

                cursor.execute("""
                    SELECT ServiceID
                    FROM FreelancerServices
                    WHERE FreelancerID = ?
                      AND ServiceID = ?
                """, (freelancer_id, service_id))

                if cursor.fetchone():

                    cursor.execute("""
                        UPDATE FreelancerServices
                        SET ServiceRate = ?,
                            AvailabilityStatus = ?
                        WHERE FreelancerID = ?
                          AND ServiceID = ?
                    """, (
                        rate,
                        availability,
                        freelancer_id,
                        service_id
                    ))

                else:

                    cursor.execute("""
                        INSERT INTO FreelancerServices
                        (
                            FreelancerID,
                            ServiceID,
                            ServiceRate,
                            AvailabilityStatus
                        )
                        VALUES (?, ?, ?, ?)
                    """, (
                        freelancer_id,
                        service_id,
                        rate,
                        availability
                    ))

                message = "Service saved successfully."

            # REMOVE SERVICE

            elif action == "remove_service":

                service_id = int(
                    request.form.get("service_id", "")
                )

                cursor.execute("""
                    DELETE FROM FreelancerServices
                    WHERE FreelancerID = ?
                      AND ServiceID = ?
                """, (
                    freelancer_id,
                    service_id
                ))

                message = "Service removed."

            else:

                abort(400)

            connection.commit()

            flash(message)

            return redirect(url_for(
                "freelancer_management.profile"
            ))

        # LOAD AVAILABLE SKILLS

        cursor.execute("""
            SELECT SkillID, SkillName
            FROM Skills
            ORDER BY SkillName
        """)

        skills = cursor.fetchall()

        # LOAD FREELANCER SKILLS

        cursor.execute("""
            SELECT
                s.SkillID,
                s.SkillName,
                fs.ProficiencyLevel,
                fs.YearsOfExperience
            FROM FreelancerSkills fs
            INNER JOIN Skills s
                ON fs.SkillID = s.SkillID
            WHERE fs.FreelancerID = ?
            ORDER BY s.SkillName
        """, (freelancer_id,))

        my_skills = cursor.fetchall()

        # LOAD AVAILABLE SERVICES

        cursor.execute("""
            SELECT ServiceID, ServiceName
            FROM Services
            ORDER BY ServiceName
        """)

        services = cursor.fetchall()

        # LOAD FREELANCER SERVICES

        cursor.execute("""
            SELECT
                s.ServiceID,
                s.ServiceName,
                fs.ServiceRate,
                fs.AvailabilityStatus
            FROM FreelancerServices fs
            INNER JOIN Services s
                ON fs.ServiceID = s.ServiceID
            WHERE fs.FreelancerID = ?
            ORDER BY s.ServiceName
        """, (freelancer_id,))

        my_services = cursor.fetchall()

        return render_template(
            "freelancer_profile.html",
            freelancer=freelancer,
            skills=skills,
            my_skills=my_skills,
            services=services,
            my_services=my_services
        )

    except (ValueError, InvalidOperation):

        if connection is not None:
            connection.rollback()

        flash("Please enter valid information.")

        return redirect(url_for(
            "freelancer_management.profile"
        ))

    except pyodbc.IntegrityError:

        if connection is not None:
            connection.rollback()

        flash("Invalid skill, service or profile information.")

        return redirect(url_for(
            "freelancer_management.profile"
        ))

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        return "Database operation failed.", 500

    finally:

        if connection is not None:
            connection.close()