IF DB_NAME() IN (N'master', N'model', N'msdb', N'tempdb')
    THROW 53001, 'Select the explicitly created application/disposable database; index installation refuses system databases.', 1;
IF DB_NAME() = N'FreelanceDB'
   AND ISNULL(TRY_CONVERT(INT, SESSION_CONTEXT(N'FreelanceDBCleanInstall')), 0) <> 1
    THROW 53001, 'FreelanceDB index installation requires the clean-install session established by schema.sql.', 1;
GO

SET ANSI_NULLS ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
GO

BEGIN TRY

    BEGIN TRANSACTION;

    -- ==========================================
    -- CHECK EXISTING DATA
    -- ==========================================

    IF EXISTS
    (
        SELECT AssignmentID
        FROM Payments
        GROUP BY AssignmentID
        HAVING COUNT(*) > 1
    )
    BEGIN
        THROW 53001,
        'Duplicate payment records exist.',
        1;
    END;

    IF EXISTS
    (
        SELECT ProjectID
        FROM Proposals
        WHERE ProposalStatus = 'Accepted'
        GROUP BY ProjectID
        HAVING COUNT(*) > 1
    )
    BEGIN
        THROW 53002,
        'Multiple accepted proposals exist.',
        1;
    END;


    -- ==========================================
    -- INDEX 01: PREVENT DUPLICATE PAYMENTS
    -- ==========================================

    IF NOT EXISTS
    (
        SELECT 1
        FROM sys.indexes
        WHERE name = 'UX_Payments_AssignmentID'
          AND object_id = OBJECT_ID('dbo.Payments')
    )
    BEGIN

        CREATE UNIQUE INDEX UX_Payments_AssignmentID
        ON dbo.Payments (AssignmentID);

    END;


    -- ==========================================
    -- INDEX 02: ONE ACCEPTED PROPOSAL PER PROJECT
    -- ==========================================

    IF NOT EXISTS
    (
        SELECT 1
        FROM sys.indexes
        WHERE name = 'UX_Proposals_AcceptedProject'
          AND object_id = OBJECT_ID('dbo.Proposals')
    )
    BEGIN

        CREATE UNIQUE INDEX UX_Proposals_AcceptedProject
        ON dbo.Proposals (ProjectID)
        WHERE ProposalStatus = 'Accepted';

    END;


    -- ==========================================
    -- INDEX 03: PUBLIC PROJECT SEARCH
    -- ==========================================

    IF NOT EXISTS
    (
        SELECT 1
        FROM sys.indexes
        WHERE name = 'IX_Projects_Status_Deadline'
          AND object_id = OBJECT_ID('dbo.Projects')
    )
    BEGIN

        CREATE NONCLUSTERED INDEX IX_Projects_Status_Deadline
        ON dbo.Projects (Status, Deadline);

    END;


    -- ==========================================
    -- INDEX 04: CLIENT PROJECT MANAGEMENT
    -- ==========================================

    IF NOT EXISTS
    (
        SELECT 1
        FROM sys.indexes
        WHERE name = 'IX_Projects_ClientID_Status'
          AND object_id = OBJECT_ID('dbo.Projects')
    )
    BEGIN

        CREATE NONCLUSTERED INDEX IX_Projects_ClientID_Status
        ON dbo.Projects (ClientID, Status);

    END;


    -- ==========================================
    -- INDEX 05: FREELANCER PROPOSALS
    -- ==========================================

    IF NOT EXISTS
    (
        SELECT 1
        FROM sys.indexes
        WHERE name = 'IX_Proposals_FreelancerID_Status'
          AND object_id = OBJECT_ID('dbo.Proposals')
    )
    BEGIN

        CREATE NONCLUSTERED INDEX IX_Proposals_FreelancerID_Status
        ON dbo.Proposals (FreelancerID, ProposalStatus);

    END;


    -- ==========================================
    -- INDEX 06: SERVICE MARKETPLACE
    -- ==========================================

    IF NOT EXISTS
    (
        SELECT 1
        FROM sys.indexes
        WHERE name = 'IX_FreelancerServices_Service_Availability'
          AND object_id = OBJECT_ID('dbo.FreelancerServices')
    )
    BEGIN

        CREATE NONCLUSTERED INDEX
            IX_FreelancerServices_Service_Availability

        ON dbo.FreelancerServices
        (
            ServiceID,
            AvailabilityStatus
        )

        INCLUDE (ServiceRate);

    END;


    COMMIT TRANSACTION;

    PRINT 'Database integrity indexes created successfully.';

END TRY

BEGIN CATCH

    IF @@TRANCOUNT > 0
        ROLLBACK TRANSACTION;

    THROW;

END CATCH;
GO
