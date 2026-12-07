# FreelanceDB coursework demonstration data

`populate_demo_data.py` builds fictional coursework data while preserving the
existing account, project, proposal, assignment, payment, and review IDs.

## Review the plan

From the repository root with the project virtual environment active, run:

```powershell
python database/populate_demo_data.py
```

Default mode is read-only. It checks that `DB_NAME` and `SELECT DB_NAME()` both
identify `FreelanceDB`, displays counts, and lists the existing placeholder
records it proposes to update. It neither displays password hashes nor reads
them in plan mode.

## Apply after review and approval

The owner has approved the nine listed content updates and population plan.
The utility also needs the explicit target flag shown below:

```powershell
python database/populate_demo_data.py --apply --confirm-target FreelanceDB
```

The utility checks the active administrator record, generates a random shared
password for new demonstration accounts, and revalidates the approved full
backup at `/var/opt/mssql/data/FreelanceDB_ManualBackup_01.bak` before opening
the data transaction. It runs `RESTORE VERIFYONLY WITH CHECKSUM`, confirms the
backup header identifies `FreelanceDB` and is no more than seven days old, then
copies it to `%USERPROFILE%\Documents\FreelanceDBBackups` with restricted
Windows permissions and verifies the SHA-256 copy. If any backup check or copy
fails, no data transaction is started. If a later database operation fails,
the transaction is rolled back.
No rows are deleted. The four confirmed temporary freelancer identities
(UserIDs 3, 4, 1002, and 1003) were replaced with the approved fictional names,
professional titles, and `@example.com` addresses during the previously
approved population. Their IDs, passwords, relationships, proposals,
assignments, payments, and reviews were preserved.

The new accounts use `@example.com` addresses. The generated password is kept
out of the console and stored with account names in
`database/demo_accounts.local.txt`, which is excluded from Git and assigned a
current-user-only Windows ACL. The utility checks generated client and
freelancer login through Flask's test client, verifies that the administrator
remains active with the same password hash, and checks Admin Reports role access
without reading or exposing the administrator's password. It checks the public
Projects, Services, and Freelancer Directory pages and a freelancer profile
and earnings page. New proposal acceptance and simulated payment records use
the existing stored procedures. Payment and review triggers remain active. The
generated payment rows are coursework simulations only; no funds are
transferred.

Do not run the apply command against any database other than the intended
`FreelanceDB`. The utility refuses a missing or different `DB_NAME`, verifies
the connected database, requires explicit `--confirm-target FreelanceDB`, and
does not contain delete, drop, truncate, or reset operations.
