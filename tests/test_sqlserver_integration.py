"""Genuine SQL Server installation and marketplace integration tests.

The tests create a random database from an explicitly configured master
connection, install the repository scripts there, and drop only that database.
They refuse to connect to or select FreelanceDB.
"""

from __future__ import annotations

import os
import re
import secrets
from datetime import date, timedelta
from pathlib import Path

import pyodbc
import pytest


pytestmark = pytest.mark.sqlserver
ROOT = Path(__file__).resolve().parents[1]
INSTALL_ORDER = (
    "schema.sql",
    "indexes.sql",
    "functions.sql",
    "views.sql",
    "triggers.sql",
    "procedures.sql",
    "verify_schema.sql",
)


class _DisposableDatabase:
    def __init__(self, name: str, connection_string: str):
        self.name = name
        self.connection_string = connection_string

    def __getitem__(self, key: str):
        return getattr(self, key)

    def __repr__(self) -> str:
        return f"<disposable SQL database {self.name!r}; connection string redacted>"


def _assert_not_live_database(database_name: str) -> None:
    if database_name.casefold() == "freelancedb":
        raise ValueError("Refusing any SQL Server test operation against FreelanceDB.")


def _database_from_connection_string(connection_string: str) -> str:
    values = []
    for segment in connection_string.split(";"):
        if "=" not in segment:
            continue
        key, value = segment.split("=", 1)
        if key.strip().casefold() in {"database", "initial catalog"}:
            value = value.strip()
            if value.startswith("{") and value.endswith("}"):
                value = value[1:-1].replace("}}", "}")
            values.append(value.strip())
    if len(values) != 1:
        raise ValueError("The admin connection string must specify exactly one database.")
    return values[0]


def _connection_string_for_database(connection_string: str, database_name: str) -> str:
    parts = connection_string.split(";")
    changed = 0
    for index, segment in enumerate(parts):
        if "=" not in segment:
            continue
        key, _value = segment.split("=", 1)
        if key.strip().casefold() in {"database", "initial catalog"}:
            parts[index] = f"{key}={database_name}"
            changed += 1
    if changed != 1:
        raise ValueError("Could not safely target the generated disposable database.")
    return ";".join(parts)


def _batches(sql_text: str):
    return [
        batch.strip()
        for batch in re.split(r"(?im)^\s*GO\s*(?:--.*)?$", sql_text)
        if batch.strip()
    ]


def _execute_script(cursor, filename: str) -> None:
    sql_text = (ROOT / "database" / filename).read_text(encoding="utf-8-sig")
    for batch in _batches(sql_text):
        cursor.execute(batch)
        if cursor.description:
            cursor.fetchall()
        while cursor.nextset():
            if cursor.description:
                cursor.fetchall()


@pytest.fixture(scope="module")
def disposable_sql_database():
    admin_connection_string = os.getenv(
        "TEST_SQLSERVER_ADMIN_CONNECTION_STRING", ""
    ).strip()
    disposable_ack = os.getenv("TEST_SQLSERVER_DISPOSABLE", "").strip().casefold()
    if not admin_connection_string and not disposable_ack:
        pytest.skip("No explicit disposable SQL Server opt-in or admin connection configured.")
    if not admin_connection_string or disposable_ack != "yes":
        pytest.fail(
            "SQL Server integration requires TEST_SQLSERVER_ADMIN_CONNECTION_STRING "
            "targeting master and TEST_SQLSERVER_DISPOSABLE=yes."
        )

    try:
        configured_database = _database_from_connection_string(admin_connection_string)
        _assert_not_live_database(configured_database)
    except ValueError as error:
        pytest.fail(str(error))
    if configured_database.casefold() != "master":
        pytest.fail("The integration admin connection must explicitly target master.")

    admin = pyodbc.connect(admin_connection_string, timeout=5, autocommit=True)
    database_name = f"FreelanceDB_Test_{secrets.token_hex(6)}"
    _assert_not_live_database(database_name)
    created = False
    previous_db_name = os.environ.get("DB_NAME")
    try:
        cursor = admin.cursor()
        cursor.execute("SELECT DB_NAME()")
        if cursor.fetchone()[0].casefold() != "master":
            pytest.fail("The SQL Server admin connection did not land in master.")
        cursor.execute("SELECT DB_ID(?)", database_name)
        if cursor.fetchone()[0] is not None:
            pytest.fail("Generated disposable database name unexpectedly already exists.")
        cursor.execute(f"CREATE DATABASE [{database_name}]")
        created = True

        target_connection_string = _connection_string_for_database(
            admin_connection_string, database_name
        )
        target = pyodbc.connect(target_connection_string, timeout=5, autocommit=True)
        try:
            target_cursor = target.cursor()
            target_cursor.execute("SELECT DB_NAME()")
            actual_database = target_cursor.fetchone()[0]
            _assert_not_live_database(actual_database)
            if actual_database != database_name:
                pytest.fail("The connection did not select the generated disposable database.")

            target_cursor.execute("SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped=0")
            if target_cursor.fetchone()[0] != 0:
                pytest.fail("Fresh disposable database unexpectedly contains user tables.")

            for filename in INSTALL_ORDER:
                _execute_script(target_cursor, filename)
        finally:
            target.close()

        os.environ["DB_NAME"] = database_name
        yield _DisposableDatabase(database_name, target_connection_string)
    finally:
        if previous_db_name is None:
            os.environ.pop("DB_NAME", None)
        else:
            os.environ["DB_NAME"] = previous_db_name
        if created:
            cleanup = admin.cursor()
            cleanup.execute(f"ALTER DATABASE [{database_name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
            cleanup.execute(f"DROP DATABASE [{database_name}]")
        admin.close()


def _connect_test_database(disposable_sql_database):
    return pyodbc.connect(
        disposable_sql_database["connection_string"], timeout=5, autocommit=True
    )


def test_fresh_install_has_all_tables_objects_indexes_and_constraints(
    disposable_sql_database,
):
    connection = _connect_test_database(disposable_sql_database)
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT DB_NAME()")
        _assert_not_live_database(cursor.fetchone()[0])

        cursor.execute(
            "SELECT name FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo') AND is_ms_shipped=0"
        )
        assert {row[0] for row in cursor.fetchall()} == {
            "Users", "Clients", "Freelancers", "Skills", "Services",
            "FreelancerSkills", "FreelancerServices", "Projects",
            "ProjectRequirements", "Proposals", "Assignments", "Payments", "Reviews",
        }

        cursor.execute(
            "SELECT name,type FROM sys.objects WHERE schema_id=SCHEMA_ID('dbo') "
            "AND name IN ('vw_FreelancerPerformance','vw_ProjectOverview',"
            "'fn_FreelancerAverageRating','fn_FreelancerTotalEarnings',"
            "'sp_AcceptProposal','sp_RecordPayment')"
        )
        assert {name: object_type.strip() for name, object_type in cursor.fetchall()} == {
            "vw_FreelancerPerformance": "V",
            "vw_ProjectOverview": "V",
            "fn_FreelancerAverageRating": "FN",
            "fn_FreelancerTotalEarnings": "FN",
            "sp_AcceptProposal": "P",
            "sp_RecordPayment": "P",
        }

        cursor.execute(
            "SELECT name,is_disabled FROM sys.triggers WHERE parent_id IN "
            "(OBJECT_ID('dbo.Payments'),OBJECT_ID('dbo.Reviews'))"
        )
        assert {row[0] for row in cursor.fetchall()} == {
            "trg_ValidatePayment", "trg_ValidateReview"
        }
        cursor.execute("SELECT COUNT(*) FROM sys.triggers WHERE is_disabled=1")
        assert cursor.fetchone()[0] == 0

        cursor.execute("SELECT name FROM sys.indexes WHERE name IN ("
                       "'UX_Payments_AssignmentID','UX_Proposals_AcceptedProject',"
                       "'IX_Projects_Status_Deadline','IX_Projects_ClientID_Status',"
                       "'IX_Proposals_FreelancerID_Status',"
                       "'IX_FreelancerServices_Service_Availability')")
        assert {row[0] for row in cursor.fetchall()} == {
            "UX_Payments_AssignmentID", "UX_Proposals_AcceptedProject",
            "IX_Projects_Status_Deadline", "IX_Projects_ClientID_Status",
            "IX_Proposals_FreelancerID_Status",
            "IX_FreelancerServices_Service_Availability",
        }

        cursor.execute("SELECT COUNT(*) FROM sys.foreign_keys WHERE is_disabled=0 AND is_not_trusted=0")
        assert cursor.fetchone()[0] >= 10
        cursor.execute("SELECT COUNT(*) FROM sys.check_constraints WHERE is_disabled=0 AND is_not_trusted=0")
        assert cursor.fetchone()[0] >= 10
        cursor.execute("SELECT COUNT(*) FROM sys.key_constraints")
        assert cursor.fetchone()[0] >= 10

        cursor.execute("DBCC CHECKCONSTRAINTS WITH ALL_CONSTRAINTS")
        violations = cursor.fetchall() if cursor.description else []
        assert violations == []

        cursor.execute("SELECT TOP (0) * FROM dbo.vw_FreelancerPerformance")
        cursor.fetchall()
        cursor.execute("SELECT TOP (0) * FROM dbo.vw_ProjectOverview")
        cursor.fetchall()
    finally:
        connection.close()


def test_live_registration_and_complete_sql_server_workflow(
    disposable_sql_database,
):
    from app import app

    old_config = {
        key: app.config.get(key)
        for key in ("TESTING", "WTF_CSRF_ENABLED")
    }
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    suffix = secrets.token_hex(5)

    def new_client(ip_octet):
        client = app.test_client()
        client.environ_base["REMOTE_ADDR"] = f"198.18.250.{ip_octet}"
        return client

    def register_and_login(email, role, name, ip_octet, **extra):
        client = new_client(ip_octet)
        form = {
            "full_name": name,
            "email": email,
            "password": "SQL-Integration-Pass-2026!",
            "role": role,
            **extra,
        }
        registered = client.post("/register", data=form)
        assert registered.status_code == 302
        login = client.post(
            "/login",
            data={"email": email, "password": form["password"]},
        )
        assert login.status_code == 302
        assert login.headers["Location"].endswith(
            "/client/dashboard" if role == "Client" else "/freelancer/dashboard"
        )
        return client

    try:
        client = register_and_login(
            f"integration-client-{suffix}@example.com",
            "Client",
            "Integration Client",
            11,
            client_type="Organization",
        )
        freelancer = register_and_login(
            f"integration-freelancer-{suffix}@example.com",
            "Freelancer",
            "Integration Freelancer",
            12,
            profile_title="Machine Learning Engineer",
            hourly_rate="7500.00",
        )
        competitor = register_and_login(
            f"integration-competitor-{suffix}@example.com",
            "Freelancer",
            "Integration Competitor",
            13,
            profile_title="Data Scientist",
            hourly_rate="8200.00",
        )

        connection = _connect_test_database(disposable_sql_database)
        connection.autocommit = False
        cursor = connection.cursor()
        cursor.execute(
            "SELECT UserID,Role,PasswordHash FROM dbo.Users WHERE Email=?",
            f"integration-client-{suffix}@example.com",
        )
        client_user_id, role, client_hash = cursor.fetchone()
        assert role == "Client" and client_hash != "SQL-Integration-Pass-2026!"
        cursor.execute(
            "SELECT UserID,Role,PasswordHash FROM dbo.Users WHERE Email=?",
            f"integration-freelancer-{suffix}@example.com",
        )
        freelancer_user_id, role, freelancer_hash = cursor.fetchone()
        assert role == "Freelancer" and freelancer_hash != "SQL-Integration-Pass-2026!"
        cursor.execute(
            "SELECT FreelancerID FROM dbo.Freelancers WHERE UserID=?", freelancer_user_id
        )
        freelancer_id = cursor.fetchone()[0]
        cursor.execute(
            "SELECT FreelancerID FROM dbo.Freelancers WHERE UserID=(SELECT UserID FROM dbo.Users WHERE Email=?)",
            f"integration-competitor-{suffix}@example.com",
        )
        competitor_id = cursor.fetchone()[0]
        cursor.execute(
            "INSERT INTO dbo.Services (ServiceName,Description) OUTPUT INSERTED.ServiceID VALUES (?,?)",
            (f"Integration AI Service {suffix}", "Fictional disposable integration service."),
        )
        service_id = cursor.fetchone()[0]
        cursor.execute(
            "INSERT INTO dbo.Skills (SkillName,Description) OUTPUT INSERTED.SkillID VALUES (?,?)",
            (f"Integration Skill {suffix}", "Fictional disposable integration skill."),
        )
        skill_id = cursor.fetchone()[0]
        connection.commit()
        connection.close()

        project_title = f"Integration Workflow Project {suffix}"
        project_response = client.post(
            "/client/projects",
            data={
                "title": project_title,
                "description": "Disposable SQL Server workflow project.",
                "service_id": str(service_id),
                "budget": "20000.00",
                "deadline": (date.today() + timedelta(days=30)).isoformat(),
                "skill_ids": [str(skill_id)],
                "required_level": "Intermediate",
            },
        )
        assert project_response.status_code == 302

        public_projects = new_client(14).get("/projects?search=" + suffix)
        assert public_projects.status_code == 200
        assert project_title in public_projects.get_data(as_text=True)
        public_services = new_client(15).get("/services")
        assert public_services.status_code == 200
        assert f"Integration AI Service {suffix}" in public_services.get_data(as_text=True)

        connection = _connect_test_database(disposable_sql_database)
        cursor = connection.cursor()
        cursor.execute("SELECT ProjectID,ClientID FROM dbo.Projects WHERE ProjectTitle=?", project_title)
        project_id, client_id = cursor.fetchone()
        cursor.execute("SELECT ClientID FROM dbo.Clients WHERE UserID=?", client_user_id)
        assert cursor.fetchone()[0] == client_id
        connection.close()

        for app_client, bid in ((freelancer, "10000.00"), (competitor, "12000.00")):
            proposal_response = app_client.post(
                f"/projects/{project_id}/apply",
                data={
                    "bid_amount": bid,
                    "delivery_days": "14",
                    "cover_letter": "Fictional SQL Server integration proposal.",
                },
            )
            assert proposal_response.status_code == 302
        duplicate_response = freelancer.post(
            f"/projects/{project_id}/apply",
            data={
                "bid_amount": "10000.00",
                "delivery_days": "14",
                "cover_letter": "Duplicate should be rejected.",
            },
        )
        assert duplicate_response.status_code == 302

        connection = _connect_test_database(disposable_sql_database)
        cursor = connection.cursor()
        cursor.execute("SELECT FreelancerID,ProposalID FROM dbo.Proposals WHERE ProjectID=? ORDER BY ProposalID", project_id)
        proposal_rows = cursor.fetchall()
        assert len(proposal_rows) == 2
        proposal_by_freelancer = {row.FreelancerID: row.ProposalID for row in proposal_rows}
        chosen_proposal = proposal_by_freelancer[freelancer_id]
        competing_proposal = proposal_by_freelancer[competitor_id]
        connection.close()

        accepted = client.post(
            f"/client/projects/{project_id}/proposals/{chosen_proposal}",
            data={"action": "accept"},
        )
        assert accepted.status_code == 302

        connection = _connect_test_database(disposable_sql_database)
        cursor = connection.cursor()
        cursor.execute("SELECT AssignmentID,AssignmentStatus FROM dbo.Assignments WHERE ProposalID=?", chosen_proposal)
        assignment_id, assignment_status = cursor.fetchone()
        assert assignment_status == "Assigned"
        cursor.execute("SELECT COUNT(*) FROM dbo.Proposals WHERE ProjectID=? AND ProposalStatus='Accepted'", project_id)
        assert cursor.fetchone()[0] == 1
        cursor.execute("SELECT ProposalStatus FROM dbo.Proposals WHERE ProposalID=?", competing_proposal)
        assert cursor.fetchone()[0] == "Rejected"
        connection.close()

        # The actual SQL Server triggers must reject invalid payment and review
        # writes and transaction rollback must leave both tables unchanged.
        for table, sql, parameters, error_number in (
            (
                "Payments",
                "INSERT INTO dbo.Payments (AssignmentID,Amount,PaymentMethod,PaymentStatus) VALUES (?,?,?,?)",
                (assignment_id, "10000.00", "Bank Transfer", "Completed"),
                "51001",
            ),
            (
                "Reviews",
                "INSERT INTO dbo.Reviews (AssignmentID,ReviewerRole,Rating,Comments) VALUES (?,?,?,?)",
                (assignment_id, "Client", 5, "Must be rejected before completion."),
                "51003",
            ),
        ):
            connection = _connect_test_database(disposable_sql_database)
            connection.autocommit = False
            cursor = connection.cursor()
            with pytest.raises(pyodbc.Error) as error:
                cursor.execute(sql, parameters)
            assert error_number in str(error.value)
            connection.rollback()
            connection.close()
            check = _connect_test_database(disposable_sql_database)
            cursor = check.cursor()
            cursor.execute(f"SELECT COUNT(*) FROM dbo.{table} WHERE AssignmentID=?", assignment_id)
            assert cursor.fetchone()[0] == 0
            check.close()

        # Reaccepting the competing proposal is rejected by the procedure;
        # direct status mutation is rejected by the filtered unique index.
        connection = _connect_test_database(disposable_sql_database)
        cursor = connection.cursor()
        with pytest.raises(pyodbc.Error) as error:
            cursor.execute(
                "EXEC dbo.sp_AcceptProposal @ProjectID=?,@ProposalID=?,@UserID=?",
                (project_id, competing_proposal, client_user_id),
            )
        assert "52001" in str(error.value)
        connection.rollback()
        with pytest.raises(pyodbc.Error):
            cursor.execute(
                "UPDATE dbo.Proposals SET ProposalStatus='Accepted' WHERE ProposalID=?",
                competing_proposal,
            )
        connection.rollback()
        cursor.execute("SELECT COUNT(*) FROM dbo.Proposals WHERE ProjectID=? AND ProposalStatus='Accepted'", project_id)
        assert cursor.fetchone()[0] == 1
        connection.close()

        started = freelancer.post(
            f"/assignments/{assignment_id}/status", data={"action": "start"}
        )
        assert started.status_code == 302
        completed = client.post(
            f"/assignments/{assignment_id}/status", data={"action": "complete"}
        )
        assert completed.status_code == 302

        payment = client.post(
            f"/payments/{assignment_id}/record", data={"payment_method": "Bank Transfer"}
        )
        assert payment.status_code == 302
        duplicate_payment = client.post(
            f"/payments/{assignment_id}/record", data={"payment_method": "Bank Transfer"}
        )
        assert duplicate_payment.status_code == 302

        client_review = client.post(
            f"/reviews/{assignment_id}/submit",
            data={"rating": "5", "comments": "Clear, professional fictional integration work."},
        )
        freelancer_review = freelancer.post(
            f"/reviews/{assignment_id}/submit",
            data={"rating": "4", "comments": "Well scoped, fictional coursework project."},
        )
        assert client_review.status_code == 302
        assert freelancer_review.status_code == 302

        connection = _connect_test_database(disposable_sql_database)
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM dbo.Payments WHERE AssignmentID=?", assignment_id)
        assert cursor.fetchone()[0] == 1
        cursor.execute("SELECT COUNT(*) FROM dbo.Reviews WHERE AssignmentID=?", assignment_id)
        assert cursor.fetchone()[0] == 2
        cursor.execute("SELECT dbo.fn_FreelancerAverageRating(?),dbo.fn_FreelancerTotalEarnings(?)", (freelancer_id, freelancer_id))
        average_rating, earnings = cursor.fetchone()
        assert float(average_rating) == 5.0
        assert float(earnings) == 10000.0
        cursor.execute("SELECT CompletedAssignments,ReviewCount,TotalEarnings FROM dbo.vw_FreelancerPerformance WHERE FreelancerID=?", freelancer_id)
        performance = cursor.fetchone()
        assert performance.CompletedAssignments == 1
        assert performance.ReviewCount == 1
        assert float(performance.TotalEarnings) == 10000.0
        cursor.execute("SELECT AcceptedProposals FROM dbo.vw_ProjectOverview WHERE ProjectID=?", project_id)
        assert cursor.fetchone()[0] == 1
        cursor.execute("DBCC CHECKCONSTRAINTS WITH ALL_CONSTRAINTS")
        assert (cursor.fetchall() if cursor.description else []) == []
        connection.close()
    finally:
        app.config.update(old_config)


def test_install_scripts_never_switch_into_live_database():
    for filename in INSTALL_ORDER + ("sample_data.sql",):
        text = (ROOT / "database" / filename).read_text(encoding="utf-8-sig")
        assert not re.search(r"(?im)^\s*USE\s+", text), filename
        assert not re.search(r"(?im)^\s*CREATE\s+DATABASE\s+\[?FreelanceDB\b", text), filename
    assert _database_from_connection_string("Server=localhost;Database=TestDB;") == "TestDB"
    with pytest.raises(ValueError, match="FreelanceDB"):
        _assert_not_live_database("FreelanceDB")
