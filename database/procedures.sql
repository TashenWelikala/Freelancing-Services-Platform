IF DB_NAME() IN (N'master', N'model', N'msdb', N'tempdb')
    THROW 53005, 'Select the explicitly created application/disposable database; procedure installation refuses system databases.', 1;
IF DB_NAME() = N'FreelanceDB'
   AND ISNULL(TRY_CONVERT(INT, SESSION_CONTEXT(N'FreelanceDBCleanInstall')), 0) <> 1
    THROW 53005, 'FreelanceDB procedure installation requires the clean-install session established by schema.sql.', 1;
GO

-- ==========================================
-- PROCEDURE 01: ACCEPT PROPOSAL
-- ==========================================

CREATE OR ALTER PROCEDURE dbo.sp_AcceptProposal

    @ProjectID INT,
    @ProposalID INT,
    @UserID INT

AS
BEGIN

    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY

        BEGIN TRANSACTION;

        -- Validate project ownership and availability

        IF NOT EXISTS
        (
            SELECT 1
            FROM Projects p WITH (UPDLOCK, HOLDLOCK)

            INNER JOIN Clients c
                ON p.ClientID = c.ClientID

            INNER JOIN Users u
                ON c.UserID = u.UserID

            WHERE p.ProjectID = @ProjectID
              AND c.UserID = @UserID
              AND u.Role = 'Client'
              AND u.IsActive = 1
              AND p.Status = 'Open'
              AND p.Deadline >= CAST(SYSDATETIME() AS DATE)
        )
        BEGIN

            THROW 52001,
            'Project is unavailable or access is denied.',
            1;

        END;

        -- Validate selected proposal

        IF NOT EXISTS
        (
            SELECT 1
            FROM Proposals pr WITH (UPDLOCK, HOLDLOCK)

            INNER JOIN Freelancers f
                ON pr.FreelancerID = f.FreelancerID

            INNER JOIN Users u
                ON f.UserID = u.UserID

            WHERE pr.ProposalID = @ProposalID
              AND pr.ProjectID = @ProjectID
              AND pr.ProposalStatus = 'Pending'
              AND f.Status = 'Active'
              AND u.Role = 'Freelancer'
              AND u.IsActive = 1
        )
        BEGIN

            THROW 52002,
            'Proposal is invalid or unavailable.',
            1;

        END;

        -- Prevent multiple assignments

        IF EXISTS
        (
            SELECT 1
            FROM Proposals pr

            LEFT JOIN Assignments a
                ON pr.ProposalID = a.ProposalID

            WHERE pr.ProjectID = @ProjectID
              AND
              (
                  pr.ProposalStatus = 'Accepted'
                  OR a.AssignmentID IS NOT NULL
              )
        )
        BEGIN

            THROW 52003,
            'This project already has an assignment.',
            1;

        END;

        -- Accept selected proposal

        UPDATE Proposals
        SET ProposalStatus = 'Accepted'
        WHERE ProposalID = @ProposalID;

        -- Reject competing proposals

        UPDATE Proposals
        SET ProposalStatus = 'Rejected'
        WHERE ProjectID = @ProjectID
          AND ProposalID <> @ProposalID
          AND ProposalStatus = 'Pending';

        -- Create project assignment

        INSERT INTO Assignments
        (
            ProposalID,
            StartDate,
            AssignmentStatus
        )
        VALUES
        (
            @ProposalID,
            CAST(SYSDATETIME() AS DATE),
            'Assigned'
        );

        -- Update project status

        UPDATE Projects
        SET Status = 'Assigned'
        WHERE ProjectID = @ProjectID;

        COMMIT TRANSACTION;

    END TRY

    BEGIN CATCH

        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        THROW;

    END CATCH;

END;
GO


-- ==========================================
-- PROCEDURE 02: RECORD PAYMENT
-- ==========================================

CREATE OR ALTER PROCEDURE dbo.sp_RecordPayment

    @AssignmentID INT,
    @UserID INT,
    @PaymentMethod NVARCHAR(30)

AS
BEGIN

    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY

        BEGIN TRANSACTION;

        DECLARE @Amount DECIMAL(12, 2);

        -- Validate payment method

        IF @PaymentMethod IS NULL
           OR @PaymentMethod NOT IN
           (
               'Bank Transfer',
               'Credit Card',
               'Debit Card',
               'Cash'
           )
        BEGIN

            THROW 52004,
            'Invalid payment method.',
            1;

        END;

        -- Validate assignment and retrieve agreed amount

        SELECT @Amount = pr.BidAmount

        FROM Assignments a WITH (UPDLOCK, HOLDLOCK)

        INNER JOIN Proposals pr
            ON a.ProposalID = pr.ProposalID

        INNER JOIN Projects p
            ON pr.ProjectID = p.ProjectID

        INNER JOIN Clients c
            ON p.ClientID = c.ClientID

        INNER JOIN Users u
            ON c.UserID = u.UserID

        WHERE a.AssignmentID = @AssignmentID
          AND c.UserID = @UserID
          AND u.Role = 'Client'
          AND u.IsActive = 1
          AND a.AssignmentStatus = 'Completed'
          AND p.Status = 'Completed'
          AND pr.ProposalStatus = 'Accepted';

        IF @Amount IS NULL
        BEGIN

            THROW 52005,
            'Assignment is incomplete or access is denied.',
            1;

        END;

        -- Prevent duplicate payments

        IF EXISTS
        (
            SELECT 1
            FROM Payments
            WHERE AssignmentID = @AssignmentID
        )
        BEGIN

            THROW 52006,
            'A payment has already been recorded.',
            1;

        END;

        -- Record payment

        INSERT INTO Payments
        (
            AssignmentID,
            Amount,
            PaymentMethod,
            PaymentStatus
        )
        VALUES
        (
            @AssignmentID,
            @Amount,
            @PaymentMethod,
            'Completed'
        );

        COMMIT TRANSACTION;

    END TRY

    BEGIN CATCH

        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        THROW;

    END CATCH;

END;
GO
