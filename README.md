# Freelance AI Services Freelancing Platform

## Setup on a new Windows computer

Install 64-bit Python 3.10 or newer, Git, Docker Desktop, and Microsoft's
ODBC Driver 18 for SQL Server. Start a SQL Server 2022 Developer container
using [Microsoft's SQL Server 2022 Docker quickstart](https://learn.microsoft.com/sql/linux/quickstart-install-connect-docker).
Keep its data in a persistent Docker volume and set the SA password through a
local secret store or a private PowerShell session; never place it in this
repository. Map SQL Server to `localhost,1433` or update `DB_SERVER` below.

Clone the repository, then from its root run:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` locally with a random `SECRET_KEY`, the SQL Server login, and its
password. The checked-in example uses placeholders for secrets and local
Docker-compatible connection settings. In SSMS or another SQL client, create
an empty `FreelanceDB` and follow the ordered, same-session steps in
[`database/INSTALLATION.md`](database/INSTALLATION.md). The clean installer
will refuse a non-empty target. Create the initial administrator using
`python create_admin.py`, which prompts for credentials without echoing the
password, then start the development server with `python app.py`.

## Local configuration

Create a local `.env` from `.env.example`, replace the placeholder secret and
database credentials, and keep `.env` out of version control. The default
settings support local HTTP development and SQL Server in Docker.

Run locally with `python app.py`. Debug mode is off by default; set
`FLASK_DEBUG=true` only for local development. `SESSION_COOKIE_SECURE` defaults
to `false` so cookies work over localhost HTTP. Set it to `true` for HTTPS
deployments. Sessions expire after 30 minutes of inactivity by default; set
`SESSION_LIFETIME_MINUTES` to change this interval. Cookies retain `HttpOnly`
and `SameSite=Lax` protections.

## Production deployment

Install dependencies from `requirements.txt`, then run the Flask WSGI app with
Waitress, for example:

```powershell
waitress-serve --listen=127.0.0.1:8000 app:app
```

For a public deployment, put Waitress behind a TLS-terminating reverse proxy,
set `SESSION_COOKIE_SECURE=true`, keep `FLASK_DEBUG=false`, and set
`DB_TRUST_SERVER_CERTIFICATE=false` when SQL Server presents a trusted
certificate. Use `DB_ENCRYPT=yes` for encrypted SQL connections. If the app is
behind a known reverse proxy, set `TRUSTED_PROXY_COUNT` to the number of trusted
proxy hops so rate limits use the client address. It defaults to `0` and does
not trust forwarded headers.

Flask-Limiter uses in-memory storage by default for local development. Each
process or server has its own counters, and counters reset on restart, so this
does not provide consistent limits across multiple workers or machines. Set
`RATELIMIT_STORAGE_URI` to a shared Redis-compatible backend in production.

Login POSTs are limited to 5 attempts per minute per client IP. Registration
POSTs are limited to 3 attempts per hour per client IP. Rate limited requests
receive a 429 response with a short retry message. The security headers include
a Content Security Policy that allows the templates' existing inline styles,
scripts, and event handlers while restricting other resource loading.

## Database installation

Use the ordered, guarded installation steps in
[database/INSTALLATION.md](database/INSTALLATION.md). Installation SQL never
switches databases and refuses SQL Server system databases. It also refuses
existing tables in a clean-install target. A fresh, empty `FreelanceDB` is
allowed when the complete installation is run in one SQL session; the
populated `FreelanceDB` remains protected. Use a disposable database for tests.
The individual scripts and their order are documented in the installation
guide. The legacy `database/sample_data.sql` is intentionally a no-op and is
not part of installation.

## Coursework demonstration data

The reusable utility at [`database/populate_demo_data.py`](database/populate_demo_data.py)
and its safety/usage notes in [`database/DEMO_DATA.md`](database/DEMO_DATA.md)
create fictional coursework examples only. It is a separate, explicitly
approved operation against the populated coursework database; it requires a
verified backup and uses a transaction. It does not create real customers or
transfer funds. Do not run it on a fresh installation or production data.

## Tests

Install dependencies with `python -m pip install -r requirements.txt`. Run the
mocked unit and route suite with `python -m pytest -m "not sqlserver"`. To run
the genuine SQL Server integration tests, first set
`TEST_SQLSERVER_ADMIN_CONNECTION_STRING` to an authorized SQL Server connection
that explicitly targets `master`, then set `TEST_SQLSERVER_DISPOSABLE=yes` and
run `python -m pytest`. The test fixture creates a randomly named
`FreelanceDB_Test_<random>` database, installs every repository SQL script in
the documented order, runs live registration and marketplace operations, and
drops only that generated test database during teardown. It refuses any
connection or selected database named `FreelanceDB`. Keep the connection
string in a process environment or secret store; do not put credentials in the
repository.

A coverage report for the mocked application suite can be generated with:

```powershell
python -m pytest -m "not sqlserver" --cov=app --cov=auth --cov=project_management --cov=project_editing --cov=proposal_management --cov=client_proposals --cov=assignment_management --cov=payment_management --cov=review_management --cov=admin_reports --cov=db --cov-report=term-missing
```
