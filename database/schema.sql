/*
    Clean-install schema. The caller must explicitly create and select the
    target database before running this file. This script never creates or
    switches databases. It allows a fresh, empty FreelanceDB only when the
    advanced scripts execute later in this same SQL session; existing
    FreelanceDB tables are always refused.

    Existing databases require a reviewed migration; do not use this script
    to upgrade them.
*/
IF DB_NAME() IN (N'master', N'model', N'msdb', N'tempdb')
    THROW 53000,
        'Select an explicitly created application or disposable database; installation scripts refuse SQL Server system databases.',
        1;
GO

IF EXISTS (SELECT 1 FROM sys.tables WHERE is_ms_shipped = 0)
BEGIN
    THROW 53000,
        'The selected database already contains user tables. Clean installation stopped; use a reviewed migration for existing databases.',
        1;
END;
GO

CREATE TABLE dbo.Users (
    UserID INT IDENTITY(1,1) PRIMARY KEY,
    Email NVARCHAR(150) NOT NULL UNIQUE,
    PasswordHash NVARCHAR(255) NOT NULL,
    Role NVARCHAR(20) NOT NULL,
    IsActive BIT NOT NULL DEFAULT 1,
    CreatedDate DATETIME2 NOT NULL DEFAULT SYSDATETIME(),

    CONSTRAINT CK_Users_Role CHECK (
        Role IN ('Admin', 'Client', 'Freelancer')
    )
);
GO

CREATE TABLE dbo.Clients (
    ClientID INT IDENTITY(1,1) PRIMARY KEY,
    UserID INT NOT NULL,
    ClientName NVARCHAR(100) NOT NULL,
    Phone NVARCHAR(20),
    ClientType NVARCHAR(20) NOT NULL,
    CreatedDate DATETIME2 DEFAULT SYSDATETIME(),

    CONSTRAINT FK_Clients_Users FOREIGN KEY (UserID)
        REFERENCES dbo.Users(UserID),
    CONSTRAINT UQ_Clients_UserID UNIQUE (UserID),
    CHECK (ClientType IN ('Individual', 'Organization'))
);
GO

CREATE TABLE dbo.Freelancers (
    FreelancerID INT IDENTITY(1,1) PRIMARY KEY,
    UserID INT NOT NULL,
    FullName NVARCHAR(100) NOT NULL,
    Phone NVARCHAR(20),
    ProfileTitle NVARCHAR(150) NOT NULL,
    Bio NVARCHAR(1000),
    HourlyRate DECIMAL(10,2) NOT NULL,
    JoinedDate DATETIME2 DEFAULT SYSDATETIME(),
    Status NVARCHAR(20) NOT NULL DEFAULT 'Active',

    CONSTRAINT FK_Freelancers_Users FOREIGN KEY (UserID)
        REFERENCES dbo.Users(UserID),
    CONSTRAINT UQ_Freelancers_UserID UNIQUE (UserID),
    CHECK (HourlyRate >= 0),
    CHECK (Status IN ('Active', 'Inactive'))
);
GO

CREATE TABLE dbo.Skills (
    SkillID INT IDENTITY(1,1) PRIMARY KEY,
    SkillName NVARCHAR(100) NOT NULL UNIQUE,
    Description NVARCHAR(500)
);
GO

CREATE TABLE dbo.Services (
    ServiceID INT IDENTITY(1,1) PRIMARY KEY,
    ServiceName NVARCHAR(100) NOT NULL UNIQUE,
    Description NVARCHAR(500)
);
GO

CREATE TABLE dbo.FreelancerSkills (
    FreelancerID INT NOT NULL,
    SkillID INT NOT NULL,
    ProficiencyLevel NVARCHAR(20) NOT NULL,
    YearsOfExperience INT DEFAULT 0,

    PRIMARY KEY (FreelancerID, SkillID),
    FOREIGN KEY (FreelancerID) REFERENCES dbo.Freelancers(FreelancerID),
    FOREIGN KEY (SkillID) REFERENCES dbo.Skills(SkillID),
    CHECK (ProficiencyLevel IN ('Beginner', 'Intermediate', 'Advanced', 'Expert')),
    CHECK (YearsOfExperience >= 0)
);
GO

CREATE TABLE dbo.FreelancerServices (
    FreelancerID INT NOT NULL,
    ServiceID INT NOT NULL,
    ServiceRate DECIMAL(10,2) NOT NULL,
    AvailabilityStatus NVARCHAR(20) NOT NULL DEFAULT 'Available',

    PRIMARY KEY (FreelancerID, ServiceID),
    FOREIGN KEY (FreelancerID) REFERENCES dbo.Freelancers(FreelancerID),
    FOREIGN KEY (ServiceID) REFERENCES dbo.Services(ServiceID),
    CHECK (ServiceRate >= 0),
    CHECK (AvailabilityStatus IN ('Available', 'Unavailable'))
);
GO

CREATE TABLE dbo.Projects (
    ProjectID INT IDENTITY(1,1) PRIMARY KEY,
    ClientID INT NOT NULL,
    ServiceID INT NOT NULL,
    ProjectTitle NVARCHAR(150) NOT NULL,
    Description NVARCHAR(2000) NOT NULL,
    Budget DECIMAL(12,2) NOT NULL,
    PostedDate DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    Deadline DATE NOT NULL,
    Status NVARCHAR(20) NOT NULL DEFAULT 'Open',

    FOREIGN KEY (ClientID) REFERENCES dbo.Clients(ClientID),
    FOREIGN KEY (ServiceID) REFERENCES dbo.Services(ServiceID),
    CHECK (Budget > 0),
    CHECK (Deadline >= CAST(PostedDate AS DATE)),
    CHECK (Status IN ('Open', 'Assigned', 'In Progress', 'Completed', 'Cancelled'))
);
GO

CREATE TABLE dbo.ProjectRequirements (
    ProjectID INT NOT NULL,
    SkillID INT NOT NULL,
    RequiredLevel NVARCHAR(20) NOT NULL,
    Notes NVARCHAR(500),

    PRIMARY KEY (ProjectID, SkillID),
    FOREIGN KEY (ProjectID) REFERENCES dbo.Projects(ProjectID),
    FOREIGN KEY (SkillID) REFERENCES dbo.Skills(SkillID),
    CHECK (RequiredLevel IN ('Beginner', 'Intermediate', 'Advanced', 'Expert'))
);
GO

CREATE TABLE dbo.Proposals (
    ProposalID INT IDENTITY(1,1) PRIMARY KEY,
    ProjectID INT NOT NULL,
    FreelancerID INT NOT NULL,
    BidAmount DECIMAL(12,2) NOT NULL,
    DeliveryDays INT NOT NULL,
    CoverLetter NVARCHAR(2000),
    ProposalDate DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    ProposalStatus NVARCHAR(20) NOT NULL DEFAULT 'Pending',

    FOREIGN KEY (ProjectID) REFERENCES dbo.Projects(ProjectID),
    FOREIGN KEY (FreelancerID) REFERENCES dbo.Freelancers(FreelancerID),
    UNIQUE (ProjectID, FreelancerID),
    CHECK (BidAmount > 0),
    CHECK (DeliveryDays > 0),
    CHECK (ProposalStatus IN ('Pending', 'Accepted', 'Rejected'))
);
GO

CREATE TABLE dbo.Assignments (
    AssignmentID INT IDENTITY(1,1) PRIMARY KEY,
    ProposalID INT NOT NULL UNIQUE,
    StartDate DATE NOT NULL,
    EndDate DATE,
    AssignmentStatus NVARCHAR(20) NOT NULL DEFAULT 'Assigned',

    FOREIGN KEY (ProposalID) REFERENCES dbo.Proposals(ProposalID),
    CHECK (EndDate IS NULL OR EndDate >= StartDate),
    CHECK (AssignmentStatus IN ('Assigned', 'In Progress', 'Completed', 'Cancelled'))
);
GO

CREATE TABLE dbo.Payments (
    PaymentID INT IDENTITY(1,1) PRIMARY KEY,
    AssignmentID INT NOT NULL,
    Amount DECIMAL(12,2) NOT NULL,
    PaymentDate DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    PaymentMethod NVARCHAR(30) NOT NULL,
    PaymentStatus NVARCHAR(20) NOT NULL DEFAULT 'Pending',

    FOREIGN KEY (AssignmentID) REFERENCES dbo.Assignments(AssignmentID),
    CHECK (Amount > 0),
    CHECK (PaymentMethod IN ('Bank Transfer', 'Credit Card', 'Debit Card', 'Cash')),
    CHECK (PaymentStatus IN ('Pending', 'Completed', 'Failed'))
);
GO

CREATE TABLE dbo.Reviews (
    ReviewID INT IDENTITY(1,1) PRIMARY KEY,
    AssignmentID INT NOT NULL,
    ReviewerRole NVARCHAR(20) NOT NULL,
    Rating INT NOT NULL,
    Comments NVARCHAR(1000),
    ReviewDate DATETIME2 NOT NULL DEFAULT SYSDATETIME(),

    FOREIGN KEY (AssignmentID) REFERENCES dbo.Assignments(AssignmentID),
    UNIQUE (AssignmentID, ReviewerRole),
    CHECK (Rating BETWEEN 1 AND 5),
    CHECK (ReviewerRole IN ('Client', 'Freelancer'))
);
GO

IF DB_NAME() = N'FreelanceDB'
    EXEC sys.sp_set_session_context
        @key = N'FreelanceDBCleanInstall',
        @value = 1;
GO
