import pyodbc

from flask import (
    render_template,
    request,
    current_app,
    abort
)

from db import get_connection


def browse_services():

    connection = None

    search = request.args.get("search", "").strip()

    service_id = request.args.get(
        "service_id", type=int
    )

    search_value = "%" + search + "%"

    try:

        connection = get_connection()
        cursor = connection.cursor()

        # ==========================================
        # SERVICE CATEGORIES
        # ==========================================

        cursor.execute("""
            SELECT
                s.ServiceID,
                s.ServiceName,
                s.Description,

                stats.AvailableFreelancers,
                stats.StartingRate

            FROM Services s

            OUTER APPLY
            (
                SELECT
                    COUNT(*) AS AvailableFreelancers,
                    MIN(fs.ServiceRate) AS StartingRate

                FROM FreelancerServices fs

                INNER JOIN Freelancers f
                    ON fs.FreelancerID = f.FreelancerID

                INNER JOIN Users u
                    ON f.UserID = u.UserID

                WHERE fs.ServiceID = s.ServiceID
                  AND fs.AvailabilityStatus = 'Available'
                  AND f.Status = 'Active'
                  AND u.IsActive = 1
                  AND u.Role = 'Freelancer'

            ) stats

            WHERE s.ServiceName LIKE ?
               OR s.Description LIKE ?

            ORDER BY s.ServiceName

        """, (
            search_value,
            search_value
        ))

        services = cursor.fetchall()

        selected_service = None
        offerings = []

        # ==========================================
        # SELECTED SERVICE AND FREELANCERS
        # ==========================================

        if service_id is not None:

            cursor.execute("""
                SELECT
                    ServiceID,
                    ServiceName,
                    Description
                FROM Services
                WHERE ServiceID = ?
            """, (service_id,))

            selected_service = cursor.fetchone()

            if not selected_service:
                abort(404)

            cursor.execute("""
                SELECT
                    f.FreelancerID,
                    f.FullName,
                    f.ProfileTitle,
                    f.Bio,
                    fs.ServiceRate,

                    dbo.fn_FreelancerAverageRating(
                        f.FreelancerID
                    ) AS AverageRating

                FROM FreelancerServices fs

                INNER JOIN Freelancers f
                    ON fs.FreelancerID = f.FreelancerID

                INNER JOIN Users u
                    ON f.UserID = u.UserID

                WHERE fs.ServiceID = ?
                  AND fs.AvailabilityStatus = 'Available'
                  AND f.Status = 'Active'
                  AND u.IsActive = 1
                  AND u.Role = 'Freelancer'

                ORDER BY fs.ServiceRate,
                         f.FullName

            """, (service_id,))

            offerings = cursor.fetchall()

        return render_template(
            "services.html",
            services=services,
            search=search,
            selected_service=selected_service,
            offerings=offerings
        )

    except pyodbc.Error:

        current_app.logger.exception(
            "Unable to load service marketplace."
        )

        return "Unable to load services.", 500

    finally:

        if connection is not None:
            connection.close()