/*
    Legacy sample-data placeholder. No records are provided by this file.
    Refuse the populated FreelanceDB and system databases if future content is
    added and this file is executed accidentally.
*/
IF DB_NAME() IN (N'FreelanceDB', N'master', N'model', N'msdb', N'tempdb')
    THROW 53020, 'Sample-data scripts must target an explicitly selected disposable database.', 1;
GO
