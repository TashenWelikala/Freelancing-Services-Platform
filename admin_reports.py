import pyodbc

from flask import render_template, current_app

from db import get_connection


def load_reports():

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        # PLATFORM SUMMARY

        cursor.execute("""
            SELECT

                (SELECT COUNT(*)
                 FROM dbo.vw_ProjectOverview)
                    AS TotalProjects,

                (SELECT COUNT(*)
                 FROM dbo.vw_ProjectOverview
                 WHERE Status = 'Completed')
                    AS CompletedProjects,

                (SELECT COUNT(*) FROM Proposals)
                    AS TotalProposals,

                (SELECT COUNT(*) FROM Proposals
                 WHERE ProposalStatus = 'Accepted')
                    AS AcceptedProposals,

                (SELECT COALESCE(SUM(Amount), 0)
                 FROM Payments
                 WHERE PaymentStatus = 'Completed')
                    AS TotalPayments,

                (SELECT COALESCE(
                    AVG(CAST(Rating AS DECIMAL(10, 2))), 0
                 )
                 FROM Reviews
                 WHERE ReviewerRole = 'Client')
                    AS AverageRating
        """)

        summary = cursor.fetchone()

        acceptance_rate = (
            summary.AcceptedProposals
            / summary.TotalProposals * 100
            if summary.TotalProposals else 0
        )

        completion_rate = (
            summary.CompletedProjects
            / summary.TotalProjects * 100
            if summary.TotalProjects else 0
        )

        # PROJECT STATUS REPORT USING VIEW

        cursor.execute("""
            SELECT
                Status,
                COUNT(*) AS TotalProjects,
                SUM(Budget) AS TotalBudget,
                AVG(Budget) AS AverageBudget

            FROM dbo.vw_ProjectOverview

            GROUP BY Status

            ORDER BY TotalProjects DESC
        """)

        project_report = cursor.fetchall()

        # PROPOSAL STATUS REPORT

        cursor.execute("""
            SELECT
                ProposalStatus,
                COUNT(*) AS TotalProposals,
                AVG(BidAmount) AS AverageBid,

                AVG(CAST(
                    DeliveryDays AS DECIMAL(10, 2)
                )) AS AverageDelivery

            FROM Proposals

            GROUP BY ProposalStatus

            ORDER BY TotalProposals DESC
        """)

        proposal_report = cursor.fetchall()

        # SERVICE DEMAND REPORT USING VIEW

        cursor.execute("""
            SELECT
                s.ServiceName,
                COUNT(p.ProjectID) AS TotalProjects,

                COALESCE(SUM(p.Budget), 0)
                    AS TotalBudget,

                AVG(p.Budget) AS AverageBudget

            FROM Services s

            LEFT JOIN dbo.vw_ProjectOverview p
                ON s.ServiceID = p.ServiceID

            GROUP BY
                s.ServiceID,
                s.ServiceName

            ORDER BY TotalProjects DESC,
                     s.ServiceName
        """)

        service_report = cursor.fetchall()

        # FREELANCER PERFORMANCE USING VIEW

        cursor.execute("""
            SELECT
                FullName,
                ProfileTitle,
                TotalAssignments,
                CompletedAssignments,
                AverageRating,
                ReviewCount,
                TotalEarnings

            FROM dbo.vw_FreelancerPerformance

            ORDER BY CompletedAssignments DESC,
                     FullName
        """)

        freelancer_report = cursor.fetchall()

        # PAYMENT REPORT

        cursor.execute("""
            SELECT
                PaymentMethod,
                PaymentStatus,
                COUNT(*) AS TotalTransactions,
                SUM(Amount) AS TotalAmount,
                AVG(Amount) AS AverageAmount

            FROM Payments

            GROUP BY
                PaymentMethod,
                PaymentStatus

            ORDER BY TotalAmount DESC
        """)

        payment_report = cursor.fetchall()

        # MONTHLY PROJECT REPORT USING VIEW

        cursor.execute("""
            SELECT
                CONVERT(CHAR(7), PostedDate, 120)
                    AS ReportMonth,

                COUNT(*) AS TotalProjects,

                SUM(Budget) AS TotalBudget

            FROM dbo.vw_ProjectOverview

            GROUP BY CONVERT(
                CHAR(7), PostedDate, 120
            )

            ORDER BY ReportMonth DESC
        """)

        monthly_report = cursor.fetchall()

        return render_template(
            "reports.html",
            summary=summary,
            acceptance_rate=acceptance_rate,
            completion_rate=completion_rate,
            project_report=project_report,
            proposal_report=proposal_report,
            service_report=service_report,
            freelancer_report=freelancer_report,
            payment_report=payment_report,
            monthly_report=monthly_report
        )

    except pyodbc.Error:

        current_app.logger.exception(
            "Report generation failed."
        )

        return "Unable to generate reports.", 500

    finally:

        if connection is not None:
            connection.close()