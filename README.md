# Freelance AI

We built this Flask and SQL Server app for our database coursework. Clients post projects and accept proposals from freelancers. The app records payments and reviews.

## Run locally on Windows

Install 64-bit Python 3.10+, Git, Docker Desktop, and ODBC Driver 18 for SQL Server. Run SQL Server 2022 Developer in Docker with a persistent volume and expose port 1433. [SQL Server Docker quickstart](https://learn.microsoft.com/sql/linux/quickstart-install-connect-docker)

Clone the repo and open PowerShell in its root.

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set a random `SECRET_KEY` and your database credentials in `.env`. Keep your credentials out of Git. If you use a different port, update `DB_SERVER`.

Create an empty `FreelanceDB` and run the install scripts in order in one SQL session. [Database setup](database/INSTALLATION.md)

```powershell
python create_admin.py
python app.py
```

Open <http://127.0.0.1:5000>.

The demo data lets us try the app with fictional accounts and simulated payments. Use it only on the existing coursework database with approval and a verified backup. [Demo data guide](database/DEMO_DATA.md)

## Tests

```powershell
python -m pytest -m "not sqlserver"
```

To test against SQL Server, set `TEST_SQLSERVER_ADMIN_CONNECTION_STRING` to a connection string for `master`, set `TEST_SQLSERVER_DISPOSABLE=yes`, and run `python -m pytest`. The tests create and drop their own database.

## Deploy

Run Waitress behind an HTTPS reverse proxy.

```powershell
waitress-serve --listen=127.0.0.1:8000 app:app
```

Keep `FLASK_DEBUG=false` and set `SESSION_COOKIE_SECURE=true`. Set `TRUSTED_PROXY_COUNT` to the number of trusted proxy hops and `RATELIMIT_STORAGE_URI` to a shared Redis backend. Use a trusted SQL Server certificate with `DB_ENCRYPT=yes` and `DB_TRUST_SERVER_CERTIFICATE=false`.
