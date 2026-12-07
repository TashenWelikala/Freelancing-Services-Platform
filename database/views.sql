IF DB_NAME() IN (N'master', N'model', N'msdb', N'tempdb')
    THROW 53004, 'Select the explicitly created application/disposable database; view installation refuses system databases.', 1;
IF DB_NAME() = N'FreelanceDB'
   AND ISNULL(TRY_CONVERT(INT, SESSION_CONTEXT(N'FreelanceDBCleanInstall')), 0) <> 1
    THROW 53004, 'FreelanceDB view installation requires the clean-install session established by schema.sql.', 1;
GO

-- ==========================================
-- VIEW 01: FREELANCER PERFORMANCE
-- ==========================================

CREATE OR ALTER VIEW dbo.vw_FreelancerPerformance
AS

SELECT

    f.FreelancerID,
    f.FullName,
    f.ProfileTitle,
    f.HourlyRate,
    f.Status,
    u.IsActive,

    (
        SELECT COUNT(*)
        FROM Proposals pr
        WHERE pr.FreelancerID = f.FreelancerID
    ) AS TotalProposals,

    (
        SELECT COUNT(*)
        FROM Proposals pr
        WHERE pr.FreelancerID = f.FreelancerID
          AND pr.ProposalStatus = 'Accepted'
    ) AS AcceptedProposals,

    (
        SELECT COUNT(*)
        FROM Assignments a
        INNER JOIN Proposals pr
            ON a.ProposalID = pr.ProposalID
        WHERE pr.FreelancerID = f.FreelancerID
    ) AS TotalAssignments,

    (
        SELECT COUNT(*)
        FROM Assignments a
        INNER JOIN Proposals pr
            ON a.ProposalID = pr.ProposalID
        WHERE pr.FreelancerID = f.FreelancerID
          AND a.AssignmentStatus = 'Completed'
    ) AS CompletedAssignments,

    (
        SELECT COUNT(*)
        FROM Reviews r
        INNER JOIN Assignments a
            ON r.AssignmentID = a.AssignmentID
        INNER JOIN Proposals pr
            ON a.ProposalID = pr.ProposalID
        INNER JOIN Projects p
            ON pr.ProjectID = p.ProjectID
        WHERE pr.FreelancerID = f.FreelancerID
          AND r.ReviewerRole = 'Client'
          AND a.AssignmentStatus = 'Completed'
          AND pr.ProposalStatus = 'Accepted'
          AND p.Status = 'Completed'
    ) AS ReviewCount,

    dbo.fn_FreelancerAverageRating(
        f.FreelancerID
    ) AS AverageRating,

    dbo.fn_FreelancerTotalEarnings(
        f.FreelancerID
    ) AS TotalEarnings

FROM Freelancers f

INNER JOIN Users u
    ON f.UserID = u.UserID;

GO


-- ==========================================
-- VIEW 02: PROJECT OVERVIEW
-- ==========================================

CREATE OR ALTER VIEW dbo.vw_ProjectOverview
AS

SELECT

    p.ProjectID,
    p.ProjectTitle,
    p.Description,
    p.Budget,
    p.PostedDate,
    p.Deadline,
    p.Status,

    c.ClientID,
    c.ClientName,
    c.ClientType,

    s.ServiceID,
    s.ServiceName,

    (
        SELECT COUNT(*)
        FROM Proposals pr
        WHERE pr.ProjectID = p.ProjectID
    ) AS TotalProposals,

    (
        SELECT COUNT(*)
        FROM Proposals pr
        WHERE pr.ProjectID = p.ProjectID
          AND pr.ProposalStatus = 'Pending'
    ) AS PendingProposals,

    (
        SELECT COUNT(*)
        FROM Proposals pr
        WHERE pr.ProjectID = p.ProjectID
          AND pr.ProposalStatus = 'Accepted'
    ) AS AcceptedProposals,

    (
        SELECT AVG(pr.BidAmount)
        FROM Proposals pr
        WHERE pr.ProjectID = p.ProjectID
    ) AS AverageBid,

    (
        SELECT STRING_AGG(
            CAST(sk.SkillName AS NVARCHAR(MAX)),
            ', '
        )
        FROM ProjectRequirements req

        INNER JOIN Skills sk
            ON req.SkillID = sk.SkillID

        WHERE req.ProjectID = p.ProjectID

    ) AS RequiredSkills

FROM Projects p

INNER JOIN Clients c
    ON p.ClientID = c.ClientID

INNER JOIN Services s
    ON p.ServiceID = s.ServiceID;

GO
