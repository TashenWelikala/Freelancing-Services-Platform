from datetime import datetime

import pyodbc
import pytest

import assignment_management
import auth
import client_proposals
import payment_management
import project_editing
import project_management
import proposal_management
import review_management
from tests.fakes import FakeConnection, row


def set_role(monkeypatch, role):
    monkeypatch.setattr(
        auth,
        "get_connection",
        lambda: FakeConnection(one=[row(Role=role, IsActive=True)]),
    )


def test_client_can_create_valid_project_and_requirements(
    client, monkeypatch, authenticate
):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection(
        one=[row(ClientID=81), row(ProjectID=901)]
    )
    monkeypatch.setattr(project_management, "get_connection", lambda: connection)

    response = client.post(
        "/client/projects",
        data={
            "title": "Build a storefront",
            "description": "Create a small online storefront.",
            "service_id": "3",
            "budget": "1250.00",
            "deadline": "2099-12-31",
            "skill_ids": ["4", "5"],
            "required_level": "Intermediate",
        },
    )

    assert response.status_code == 302
    statements = [sql for sql, _ in connection.fake_cursor.calls]
    assert any("INSERT INTO Projects" in sql for sql in statements)
    assert sum("INSERT INTO ProjectRequirements" in sql for sql in statements) == 2
    assert connection.commits == 1


def test_invalid_project_creation_does_not_insert(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection(one=[row(ClientID=81)])
    monkeypatch.setattr(project_management, "get_connection", lambda: connection)

    response = client.post(
        "/client/projects",
        data={
            "title": "",
            "description": "description",
            "service_id": "3",
            "budget": "0",
            "deadline": "2000-01-01",
            "skill_ids": ["4"],
            "required_level": "Unknown",
        },
    )

    assert response.status_code == 302
    assert not any("INSERT INTO Projects" in sql for sql, _ in connection.fake_cursor.calls)
    assert connection.commits == 0


def test_project_edit_updates_only_owned_open_project(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection(
        one=[
            row(ProjectID=901, Status="Open", PostedDate=datetime(2026, 1, 1)),
            row(TotalProposals=0, AcceptedProposals=0, TotalAssignments=0),
        ]
    )
    monkeypatch.setattr(project_editing, "get_connection", lambda: connection)
    response = client.post(
        "/client/manage-projects/901",
        data={
            "action": "edit",
            "project_title": "Updated project",
            "description": "Updated description",
            "budget": "500.00",
            "deadline": "2099-12-31",
        },
    )
    assert response.status_code == 302
    assert any("UPDATE Projects" in sql for sql, _ in connection.fake_cursor.calls)
    assert connection.commits == 1


def test_invalid_project_edit_does_not_update(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection(
        one=[
            row(ProjectID=901, Status="Open", PostedDate=datetime(2026, 1, 1)),
            row(TotalProposals=0, AcceptedProposals=0, TotalAssignments=0),
        ]
    )
    monkeypatch.setattr(project_editing, "get_connection", lambda: connection)
    response = client.post(
        "/client/manage-projects/901",
        data={
            "action": "edit",
            "project_title": "",
            "description": "description",
            "budget": "0",
            "deadline": "2000-01-01",
        },
    )
    assert response.status_code == 302
    assert not any("UPDATE Projects" in sql for sql, _ in connection.fake_cursor.calls)
    assert connection.rollbacks == 1


def test_project_cancellation_rejects_pending_proposals(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection(
        one=[
            row(ProjectID=901, Status="Open", PostedDate=datetime(2026, 1, 1)),
            row(TotalProposals=2, AcceptedProposals=0, TotalAssignments=0),
        ]
    )
    monkeypatch.setattr(project_editing, "get_connection", lambda: connection)
    response = client.post(
        "/client/manage-projects/901", data={"action": "cancel"}
    )
    statements = [sql for sql, _ in connection.fake_cursor.calls]
    assert response.status_code == 302
    assert any("UPDATE Proposals" in sql for sql in statements)
    assert any("Status = 'Cancelled'" in sql for sql in statements)
    assert connection.commits == 1


def test_client_cannot_edit_another_users_project(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection(one=[None])
    monkeypatch.setattr(project_editing, "get_connection", lambda: connection)
    response = client.post(
        "/client/manage-projects/999", data={"action": "cancel"}
    )
    assert response.status_code == 404
    assert not any("UPDATE" in sql for sql, _ in connection.fake_cursor.calls)


def test_duplicate_proposal_is_rejected_before_insert(client, monkeypatch, authenticate):
    authenticate(user_id=41, role="Freelancer")
    set_role(monkeypatch, "Freelancer")
    connection = FakeConnection(
        one=[
            row(FreelancerID=70),
            row(ProjectID=901, ProjectTitle="Open job"),
            row(ProposalID=300),
        ]
    )
    monkeypatch.setattr(proposal_management, "get_connection", lambda: connection)
    response = client.post(
        "/projects/901/apply",
        data={"bid_amount": "500", "delivery_days": "5", "cover_letter": "I can help."},
    )
    assert response.status_code == 302
    assert not any("INSERT INTO Proposals" in sql for sql, _ in connection.fake_cursor.calls)
    assert connection.commits == 0


def test_new_proposal_is_saved_for_open_project(client, monkeypatch, authenticate):
    authenticate(user_id=41, role="Freelancer")
    set_role(monkeypatch, "Freelancer")
    connection = FakeConnection(
        one=[row(FreelancerID=70), row(ProjectID=901), None]
    )
    monkeypatch.setattr(proposal_management, "get_connection", lambda: connection)
    response = client.post(
        "/projects/901/apply",
        data={"bid_amount": "500", "delivery_days": "5", "cover_letter": "I can help."},
    )
    assert response.status_code == 302
    assert any("INSERT INTO Proposals" in sql for sql, _ in connection.fake_cursor.calls)
    assert connection.commits == 1


def test_proposal_acceptance_calls_assignment_procedure(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection()
    monkeypatch.setattr(client_proposals, "get_connection", lambda: connection)
    response = client.post(
        "/client/projects/901/proposals/300", data={"action": "accept"}
    )
    assert response.status_code == 302
    assert "EXEC dbo.sp_AcceptProposal" in connection.fake_cursor.calls[0][0]
    assert connection.fake_cursor.calls[0][1][0] == (901, 300, 31)
    assert connection.commits == 1


@pytest.mark.parametrize(
    ("role", "action", "initial_assignment", "initial_project", "updates"),
    [
        ("Freelancer", "start", "Assigned", "Assigned", 2),
        ("Client", "complete", "In Progress", "In Progress", 2),
    ],
)
def test_assignment_status_transitions(
    client, monkeypatch, authenticate, role, action,
    initial_assignment, initial_project, updates,
):
    authenticate(user_id=41 if role == "Freelancer" else 31, role=role)
    set_role(monkeypatch, role)
    connection = FakeConnection(
        one=[row(
            AssignmentID=600,
            AssignmentStatus=initial_assignment,
            ProjectID=901,
            ProjectStatus=initial_project,
            ProposalStatus="Accepted",
            FreelancerStatus="Active",
        )]
    )
    monkeypatch.setattr(assignment_management, "get_connection", lambda: connection)
    response = client.post(
        "/assignments/600/status", data={"action": action}
    )
    update_statements = [
        sql for sql, _ in connection.fake_cursor.calls if "UPDATE" in sql
    ]
    assert response.status_code == 302
    assert len(update_statements) == updates
    assert connection.commits == 1


def test_assignment_transition_rejects_wrong_role(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    monkeypatch.setattr(
        assignment_management,
        "get_connection",
        lambda: pytest.fail("wrong-role transition must stop before SQL"),
    )
    assert client.post("/assignments/600/status", data={"action": "start"}).status_code == 403


def test_invalid_payment_method_is_rejected_before_sql(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    monkeypatch.setattr(
        payment_management,
        "get_connection",
        lambda: pytest.fail("invalid payment method must stop before SQL"),
    )
    assert client.post(
        "/payments/600/record", data={"payment_method": "Crypto"}
    ).status_code == 400


def test_payment_recording_uses_stored_procedure(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection()
    monkeypatch.setattr(payment_management, "get_connection", lambda: connection)
    response = client.post(
        "/payments/600/record", data={"payment_method": "Credit Card"}
    )
    assert response.status_code == 302
    assert "EXEC dbo.sp_RecordPayment" in connection.fake_cursor.calls[0][0]
    assert connection.commits == 1


def test_duplicate_payment_error_is_reported(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection()

    def duplicate_payment(*_args, **_kwargs):
        raise pyodbc.Error("(52006) A payment has already been recorded.")

    connection.fake_cursor.execute = duplicate_payment
    monkeypatch.setattr(payment_management, "get_connection", lambda: connection)
    response = client.post(
        "/payments/600/record", data={"payment_method": "Cash"}
    )
    assert response.status_code == 302
    assert connection.rollbacks == 1
    with client.session_transaction() as session:
        assert "A payment has already been recorded." in str(session.get("_flashes"))


def test_invalid_review_rating_stops_before_database(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    monkeypatch.setattr(
        review_management,
        "get_connection",
        lambda: pytest.fail("invalid rating must stop before SQL"),
    )
    assert client.post(
        "/reviews/600/submit", data={"rating": "8", "comments": "bad"}
    ).status_code == 302


def test_client_cannot_review_another_users_assignment(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection(one=[None])
    monkeypatch.setattr(review_management, "get_connection", lambda: connection)
    response = client.post(
        "/reviews/600/submit", data={"rating": "5", "comments": "Great"}
    )
    assert response.status_code == 404
    assert not any("INSERT INTO Reviews" in sql for sql, _ in connection.fake_cursor.calls)


def test_duplicate_review_is_not_inserted(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection(
        one=[row(AssignmentID=600), row(ReviewID=45)]
    )
    monkeypatch.setattr(review_management, "get_connection", lambda: connection)
    response = client.post(
        "/reviews/600/submit", data={"rating": "5", "comments": "Great work"}
    )
    assert response.status_code == 302
    assert not any("INSERT INTO Reviews" in sql for sql, _ in connection.fake_cursor.calls)
    assert connection.commits == 0


def test_valid_review_is_inserted(client, monkeypatch, authenticate):
    authenticate(user_id=31, role="Client")
    set_role(monkeypatch, "Client")
    connection = FakeConnection(one=[row(AssignmentID=600), None])
    monkeypatch.setattr(review_management, "get_connection", lambda: connection)
    response = client.post(
        "/reviews/600/submit", data={"rating": "5", "comments": "Great work"}
    )
    assert response.status_code == 302
    assert any("INSERT INTO Reviews" in sql for sql, _ in connection.fake_cursor.calls)
    assert connection.commits == 1
