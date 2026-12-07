from db import get_connection


def get_admin_stats():

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                (SELECT COUNT(*) FROM Users),
                (SELECT COUNT(*) FROM Clients),
                (SELECT COUNT(*) FROM Freelancers),
                (SELECT COUNT(*) FROM Projects),
                (SELECT COUNT(*) FROM Proposals
                 WHERE ProposalStatus = 'Pending'),
                (SELECT COALESCE(SUM(Amount), 0)
                 FROM Payments
                 WHERE PaymentStatus = 'Completed')
        """)

        result = cursor.fetchone()

        return {
            "total_users": result[0],
            "total_clients": result[1],
            "total_freelancers": result[2],
            "total_projects": result[3],
            "pending_proposals": result[4],
            "total_revenue": result[5]
        }

    finally:
        connection.close()