import re
from datetime import timedelta

import pyodbc
import pytest
from werkzeug.security import check_password_hash, generate_password_hash

import admin_reports
import app as app_module
import auth
import db
import freelancer_management
import project_management
import review_management
import service_management
from tests.fakes import FakeConnection, row


def role_connection(role="Client", active=True):
    return FakeConnection(one=[row(Role=role, IsActive=active)])


def test_public_pages_and_navigation(client, monkeypatch):
    monkeypatch.setattr(project_management, "get_connection", FakeConnection)
    monkeypatch.setattr(service_management, "get_connection", FakeConnection)
    monkeypatch.setattr(freelancer_management, "get_connection", FakeConnection)
    monkeypatch.setattr(review_management, "get_connection", FakeConnection)

    home = client.get("/")
    assert home.status_code == 200
    assert b'href="/projects"' in home.data
    assert b'href="/freelancers"' in home.data
    assert b'href="/services"' in home.data
    assert client.get("/projects").status_code == 200
    assert client.get("/freelancers").status_code == 200
    assert client.get("/services").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200


@pytest.mark.parametrize(
    ("role", "extra", "expected_profile_table"),
    [
        ("Client", {"client_type": "Individual"}, "INSERT INTO Clients"),
        (
            "Freelancer",
            {"profile_title": "Designer", "hourly_rate": "75.00"},
            "INSERT INTO Freelancers",
        ),
    ],
)
def test_registration_creates_profile_and_hashes_password(
    client, monkeypatch, role, extra, expected_profile_table
):
    connection = FakeConnection(one=[row(UserID=501)])
    monkeypatch.setattr(auth, "get_connection", lambda: connection)

    response = client.post(
        "/register",
        data={
            "full_name": "Taylor Example",
            "email": "TAYLOR@example.test",
            "password": "long-password-123",
            "role": role,
            **extra,
        },
    )

    assert response.status_code == 302
    assert len(connection.fake_cursor.calls) == 2
    user_sql, user_parameters = connection.fake_cursor.calls[0]
    profile_sql, profile_parameters = connection.fake_cursor.calls[1]
    assert "INSERT INTO Users" in user_sql
    assert expected_profile_table in profile_sql
    assert "email@example.test" not in user_sql
    email, password_hash, saved_role = user_parameters[0]
    assert email == "taylor@example.test"
    assert saved_role == role
    assert password_hash != "long-password-123"
    assert check_password_hash(password_hash, "long-password-123")
    assert profile_parameters[0][0] == 501
    assert connection.commits == 1


@pytest.mark.parametrize(
    "data",
    [
        {"full_name": "Name", "email": "x@example.test", "password": "short", "role": "Client", "client_type": "Individual"},
        {"full_name": "Name", "email": "x@example.test", "password": "long-password", "role": "Client", "client_type": "Unknown"},
        {"full_name": "Name", "email": "x@example.test", "password": "long-password", "role": "Freelancer", "profile_title": "Designer", "hourly_rate": "NaN"},
        {"full_name": "Name", "email": "x@example.test", "password": "long-password", "role": "Admin"},
    ],
)
def test_registration_rejects_invalid_input_without_database(client, monkeypatch, data):
    def database_must_not_be_called():
        pytest.fail("invalid registration reached the database")

    monkeypatch.setattr(auth, "get_connection", database_must_not_be_called)
    assert client.post("/register", data=data).status_code == 400


@pytest.mark.parametrize("role, endpoint", [
    ("Admin", "/admin/dashboard"),
    ("Client", "/client/dashboard"),
    ("Freelancer", "/freelancer/dashboard"),
])
def test_valid_login_sets_session_and_redirects(client, monkeypatch, role, endpoint):
    password_hash = generate_password_hash("correct-password")
    connection = FakeConnection(
        one=[row(901, password_hash, role, True)]
    )
    monkeypatch.setattr(auth, "get_connection", lambda: connection)

    response = client.post(
        "/login",
        data={"email": "USER@example.test", "password": "correct-password"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith(endpoint)
    with client.session_transaction() as session:
        assert session["user_id"] == 901
        assert session["role"] == role
        assert session.permanent is True


@pytest.mark.parametrize(
    "user",
    [
        None,
        row(901, generate_password_hash("different-password"), "Client", True),
        row(901, generate_password_hash("correct-password"), "Client", False),
    ],
)
def test_invalid_login_is_rejected(client, monkeypatch, user):
    connection = FakeConnection(one=[user])
    monkeypatch.setattr(auth, "get_connection", lambda: connection)
    response = client.post(
        "/login",
        data={"email": "user@example.test", "password": "correct-password"},
    )
    assert response.status_code == 401
    assert b"Invalid email or password" in response.data


def test_password_hash_verification_rejects_wrong_password():
    password_hash = generate_password_hash("correct-password")
    assert check_password_hash(password_hash, "correct-password")
    assert not check_password_hash(password_hash, "wrong-password")


def test_role_check_redirects_anonymous_user(client):
    response = client.get("/reports")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_role_check_forbids_client_from_admin_reports(client, monkeypatch, authenticate):
    authenticate(role="Client")
    monkeypatch.setattr(auth, "get_connection", lambda: role_connection("Client"))
    assert client.get("/reports").status_code == 403


def test_role_check_clears_inactive_session(client, monkeypatch, authenticate):
    authenticate(role="Client")
    monkeypatch.setattr(auth, "get_connection", lambda: role_connection("Client", False))
    response = client.get("/client/dashboard")
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert not session


def test_admin_reports_are_available_only_to_admin(client, monkeypatch, authenticate):
    authenticate(role="Admin")
    monkeypatch.setattr(auth, "get_connection", lambda: role_connection("Admin"))
    summary = row(
        TotalProjects=4,
        CompletedProjects=2,
        TotalProposals=5,
        AcceptedProposals=3,
        TotalPayments=100,
        AverageRating=4.5,
    )
    connection = FakeConnection(one=[summary], many=[[], [], [], [], [], []])
    monkeypatch.setattr(admin_reports, "get_connection", lambda: connection)
    response = client.get("/reports")
    assert response.status_code == 200
    assert b"Reports" in response.data
    queries = "\n".join(sql for sql, _ in connection.fake_cursor.calls)
    assert "vw_ProjectOverview" in queries
    assert "vw_FreelancerPerformance" in queries


def test_csrf_rejects_post_without_token(client, app, monkeypatch):
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post("/login", data={"email": "x", "password": "x"})
    assert response.status_code == 400


def test_csrf_token_allows_login_request_to_reach_view(client, app, monkeypatch):
    app.config["WTF_CSRF_ENABLED"] = True
    monkeypatch.setattr(auth, "get_connection", lambda: FakeConnection(one=[None]))
    page = client.get("/login")
    token_match = re.search(rb'name="csrf_token"\s+value="([^"]+)"', page.data)
    assert token_match
    response = client.post(
        "/login",
        data={
            "csrf_token": token_match.group(1).decode(),
            "email": "nobody@example.test",
            "password": "x",
        },
    )
    assert response.status_code == 401


def test_login_rate_limit_returns_friendly_429(client, monkeypatch):
    def fail_fast():
        raise pyodbc.Error("mock database unavailable")

    monkeypatch.setattr(auth, "get_connection", fail_fast)
    responses = [
        client.post("/login", data={"email": "x", "password": "x"})
        for _ in range(6)
    ]
    assert [response.status_code for response in responses[:5]] == [500] * 5
    assert responses[-1].status_code == 429
    assert b"Too many attempts" in responses[-1].data


def test_registration_rate_limit_returns_friendly_429(client, monkeypatch):
    def database_must_not_be_called():
        pytest.fail("invalid role should be rejected before database access")

    monkeypatch.setattr(auth, "get_connection", database_must_not_be_called)
    responses = [
        client.post("/register", data={"role": "invalid"})
        for _ in range(4)
    ]
    assert [response.status_code for response in responses[:3]] == [400] * 3
    assert responses[-1].status_code == 429


def test_security_headers_and_local_session_policy(client, app):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    policy = response.headers["Content-Security-Policy"]
    assert "style-src 'self' 'unsafe-inline'" in policy
    assert "script-src 'self' 'unsafe-inline'" in policy
    assert app.config["SESSION_COOKIE_SECURE"] is False
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert app.config["PERMANENT_SESSION_LIFETIME"] == timedelta(minutes=30)


def test_production_session_cookie_can_be_secure(client, app, monkeypatch):
    monkeypatch.setitem(app.config, "SESSION_COOKIE_SECURE", True)
    with client.session_transaction() as session:
        session.permanent = True
        session["probe"] = "cookie-options"
    response = client.get("/")
    cookie = response.headers.get("Set-Cookie", "")
    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


def test_sql_server_connection_failure_is_handled_by_login(client, monkeypatch):
    monkeypatch.setattr(auth, "get_connection", lambda: (_ for _ in ()).throw(pyodbc.Error("unavailable")))
    response = client.post("/login", data={"email": "x", "password": "x"})
    assert response.status_code == 500
    assert b"Database connection failed" in response.data


def test_db_connection_passes_configured_tls_options(monkeypatch):
    captured = {}
    monkeypatch.setenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    monkeypatch.setenv("DB_SERVER", "localhost,1433")
    monkeypatch.setenv("DB_NAME", "Disposable_Test_DB")
    monkeypatch.setenv("DB_USER", "test-user")
    monkeypatch.setenv("DB_PASSWORD", "test-password")
    monkeypatch.setenv("DB_ENCRYPT", "no")
    monkeypatch.setenv("DB_TRUST_SERVER_CERTIFICATE", "false")

    def fake_connect(connection_string, timeout):
        captured["connection_string"] = connection_string
        captured["timeout"] = timeout
        return object()

    monkeypatch.setattr(db.pyodbc, "connect", fake_connect)
    db.get_connection()
    assert "Encrypt=no;" in captured["connection_string"]
    assert "TrustServerCertificate=no;" in captured["connection_string"]
    assert captured["timeout"] == 5


def test_advanced_sql_objects_are_wired_to_application_contract():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    procedures = (root / "database" / "procedures.sql").read_text()
    triggers = (root / "database" / "triggers.sql").read_text()
    functions = (root / "database" / "functions.sql").read_text()
    views = (root / "database" / "views.sql").read_text()
    indexes = (root / "database" / "indexes.sql").read_text()

    for object_name in ("sp_AcceptProposal", "sp_RecordPayment"):
        assert f"CREATE OR ALTER PROCEDURE dbo.{object_name}" in procedures
    accept_procedure = procedures.split(
        "CREATE OR ALTER PROCEDURE dbo.sp_AcceptProposal", 1
    )[1].split("CREATE OR ALTER PROCEDURE dbo.sp_RecordPayment", 1)[0]
    assert "INSERT INTO Assignments" in accept_procedure
    payment_procedure = procedures.split(
        "CREATE OR ALTER PROCEDURE dbo.sp_RecordPayment", 1
    )[1]
    assert "FROM Payments" in payment_procedure
    assert "THROW 52006" in payment_procedure
    assert "Payment amount must match" in triggers
    for object_name in ("trg_ValidatePayment", "trg_ValidateReview"):
        assert f"CREATE OR ALTER TRIGGER dbo.{object_name}" in triggers
    for object_name in ("fn_FreelancerAverageRating", "fn_FreelancerTotalEarnings"):
        assert f"CREATE OR ALTER FUNCTION dbo.{object_name}" in functions
    for object_name in ("vw_FreelancerPerformance", "vw_ProjectOverview"):
        assert f"CREATE OR ALTER VIEW dbo.{object_name}" in views
    assert "UX_Payments_AssignmentID" in indexes
    assert "UX_Proposals_AcceptedProject" in indexes


def test_sql_installation_files_cannot_switch_into_freelancedb():
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    installation_files = (
        "schema.sql", "indexes.sql", "functions.sql", "views.sql",
        "triggers.sql", "procedures.sql", "verify_schema.sql", "sample_data.sql",
    )
    for filename in installation_files:
        sql = (root / "database" / filename).read_text(encoding="utf-8-sig")
        assert not re.search(r"(?im)^\s*USE\s+", sql), filename
        if filename != "sample_data.sql":
            assert "N'FreelanceDB'" in sql, filename
    schema = (root / "database" / "schema.sql").read_text(encoding="utf-8-sig")
    assert "IF EXISTS (SELECT 1 FROM sys.tables WHERE is_ms_shipped = 0)" in schema
    assert "sp_set_session_context" in schema
    for filename in ("indexes.sql", "functions.sql", "views.sql", "triggers.sql", "procedures.sql", "verify_schema.sql"):
        sql = (root / "database" / filename).read_text(encoding="utf-8-sig")
        assert "SESSION_CONTEXT(N'FreelanceDBCleanInstall')" in sql, filename
