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


review_management = Blueprint(
    "review_management", __name__
)


# ==========================================
# VIEW REVIEWS
# ==========================================

@review_management.route("/reviews")
@role_required("Client", "Freelancer")
def reviews():

    connection = None

    role = session["role"]
    user_id = session["user_id"]

    other_role = (
        "Freelancer" if role == "Client" else "Client"
    )

    try:

        connection = get_connection()
        cursor = connection.cursor()

        query = """
            SELECT
                a.AssignmentID,
                p.ProjectTitle,
                c.ClientName,
                f.FullName AS FreelancerName,

                own.ReviewID,
                own.Rating,
                own.Comments,
                own.ReviewDate,

                other.Rating AS ReceivedRating,
                other.Comments AS ReceivedComments

            FROM Assignments a

            INNER JOIN Proposals pr
                ON a.ProposalID = pr.ProposalID

            INNER JOIN Projects p
                ON pr.ProjectID = p.ProjectID

            INNER JOIN Clients c
                ON p.ClientID = c.ClientID

            INNER JOIN Freelancers f
                ON pr.FreelancerID = f.FreelancerID

            LEFT JOIN Reviews own
                ON a.AssignmentID = own.AssignmentID
                AND own.ReviewerRole = ?

            LEFT JOIN Reviews other
                ON a.AssignmentID = other.AssignmentID
                AND other.ReviewerRole = ?

            WHERE a.AssignmentStatus = 'Completed'
              AND p.Status = 'Completed'
              AND pr.ProposalStatus = 'Accepted'
        """

        if role == "Client":

            query += " AND c.UserID = ?"

        else:

            query += " AND f.UserID = ?"

        query += " ORDER BY a.AssignmentID DESC"

        cursor.execute(
            query,
            (role, other_role, user_id)
        )

        records = cursor.fetchall()

        return render_template(
            "reviews.html",
            reviews=records,
            role=role
        )

    except pyodbc.Error:

        return "Unable to load reviews.", 500

    finally:

        if connection is not None:
            connection.close()


# ==========================================
# SUBMIT REVIEW
# ==========================================

@review_management.route(
    "/reviews/<int:assignment_id>/submit",
    methods=["POST"]
)
@role_required("Client", "Freelancer")
def submit_review(assignment_id):

    role = session["role"]
    user_id = session["user_id"]

    rating = request.form.get("rating", type=int)

    comments = request.form.get(
        "comments", ""
    ).strip()

    if (
        rating not in (1, 2, 3, 4, 5)
        or len(comments) > 500
    ):

        flash("Please enter a valid review.")

        return redirect(url_for(
            "review_management.reviews"
        ))

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        # CHECK ASSIGNMENT OWNERSHIP

        query = """
            SELECT
                a.AssignmentID,
                a.AssignmentStatus

            FROM Assignments a WITH (UPDLOCK, HOLDLOCK)

            INNER JOIN Proposals pr
                ON a.ProposalID = pr.ProposalID

            INNER JOIN Projects p
                ON pr.ProjectID = p.ProjectID

            INNER JOIN Clients c
                ON p.ClientID = c.ClientID

            INNER JOIN Freelancers f
                ON pr.FreelancerID = f.FreelancerID

            WHERE a.AssignmentID = ?
              AND a.AssignmentStatus = 'Completed'
              AND p.Status = 'Completed'
              AND pr.ProposalStatus = 'Accepted'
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

        # CHECK FOR EXISTING REVIEW

        cursor.execute("""
            SELECT ReviewID
            FROM Reviews
            WHERE AssignmentID = ?
              AND ReviewerRole = ?
        """, (assignment_id, role))

        if cursor.fetchone():

            flash("You have already reviewed this assignment.")

            return redirect(url_for(
                "review_management.reviews"
            ))

        # SAVE REVIEW

        cursor.execute("""
            INSERT INTO Reviews
            (
                AssignmentID,
                ReviewerRole,
                Rating,
                Comments
            )
            VALUES (?, ?, ?, ?)
        """, (
            assignment_id,
            role,
            rating,
            comments
        ))

        connection.commit()

        flash("Review submitted successfully.")

        return redirect(url_for(
            "review_management.reviews"
        ))

    except pyodbc.IntegrityError:

        if connection is not None:
            connection.rollback()

        flash("Duplicate or invalid review.")

        return redirect(url_for(
            "review_management.reviews"
        ))

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        return "Unable to submit review.", 500

    finally:

        if connection is not None:
            connection.close()


# ==========================================
# PUBLIC FREELANCER RATINGS
# ==========================================

@review_management.app_context_processor
def freelancer_ratings():

    if request.endpoint != "freelancers":

        return {}

    connection = get_connection()

    try:

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                pr.FreelancerID,
                AVG(CAST(r.Rating AS DECIMAL(10, 2)))
                    AS AverageRating,
                COUNT(*) AS ReviewCount

            FROM Reviews r

            INNER JOIN Assignments a
                ON r.AssignmentID = a.AssignmentID

            INNER JOIN Proposals pr
                ON a.ProposalID = pr.ProposalID

            INNER JOIN Projects p
                ON pr.ProjectID = p.ProjectID

            WHERE r.ReviewerRole = 'Client'
              AND a.AssignmentStatus = 'Completed'
              AND p.Status = 'Completed'
              AND pr.ProposalStatus = 'Accepted'

            GROUP BY pr.FreelancerID
        """)

        records = cursor.fetchall()

        ratings = {
            row.FreelancerID: {
                "average": row.AverageRating,
                "count": row.ReviewCount
            }
            for row in records
        }

        return {"freelancer_ratings": ratings}

    finally:

        connection.close()