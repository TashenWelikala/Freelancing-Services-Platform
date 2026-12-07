# SQL Server clean installation

These scripts install the platform into the database selected by the SQL
connection. They contain no `USE` statements and never create or select a
database implicitly. They refuse SQL Server system databases. The schema
script refuses any target containing user tables. A fresh, empty database
named `FreelanceDB` is allowed; after schema creation, advanced scripts require
the session marker set by `schema.sql`, and `verify_schema.sql` clears it. The
populated `FreelanceDB` has user tables and no marker, so the scripts stop.

## Safe clean-install order

1. Create a new empty disposable database from an authorized connection to
   `master`, using a name other than `FreelanceDB`, for example
   `FreelanceDB_Install_Test`.
2. Open a SQL Server connection whose database/catalog is exactly that target.
   Confirm the selected database before running scripts. Keep the same session
   open for every script, including final verification.
3. Run these scripts in order, each in that selected database context:

   1. `schema.sql` — creates the 13 tables, keys, foreign keys, unique and
      check constraints. It stops if user tables already exist.
   2. `indexes.sql` — creates six additional indexes, including unique guards
      against duplicate payments and multiple accepted proposals.
   3. `functions.sql` — creates both scalar user-defined functions.
   4. `views.sql` — creates both reporting views.
   5. `triggers.sql` — creates payment and review validation triggers.
   6. `procedures.sql` — creates proposal acceptance and payment procedures.
   7. `verify_schema.sql` — checks the selected database's core schema.

The `GO` lines separate SQL Server batches. Use SSMS with the database selected
in the database dropdown or one `sqlcmd -d <target-database>` session; do not
combine these scripts with a command that switches databases. If the new
database is named `FreelanceDB`, the same session is required so the
installation marker survives between scripts. The legacy
`sample_data.sql` is intentionally an empty placeholder and is not part of
installation or integration testing.

## Safe reruns

`schema.sql` is a clean-install script, not a migration. It refuses to run if
the selected database already has user tables. Do not rerun it against an
existing database. The advanced-object scripts use `CREATE OR ALTER` or
conditional index creation, but should only be rerun on the explicitly
selected disposable database during installation verification. Never use
these scripts to repair or reset the populated `FreelanceDB`.

## Automated SQL Server integration

The `sqlserver` pytest suite requires an explicit connection string targeting
`master` and `TEST_SQLSERVER_DISPOSABLE=yes`. It generates a random database
name, confirms the server selected that name, installs the scripts above,
executes genuine registrations, project/proposal/assignment/payment/review
workflows, trigger failures and duplicate-prevention checks, and drops only the
database it created. It does not read or change rows in `FreelanceDB`.
