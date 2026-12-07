import os
import uuid

import pytest

os.environ.update(
    {
        "SECRET_KEY": "pytest-only-secret-key",
        "FLASK_DEBUG": "false",
        "SESSION_COOKIE_SECURE": "false",
        "SESSION_LIFETIME_MINUTES": "30",
        "RATELIMIT_STORAGE_URI": "memory://",
        "TRUSTED_PROXY_COUNT": "0",
    }
)

from app import app as flask_app


@pytest.fixture
def app():
    previous = {
        key: flask_app.config.get(key)
        for key in ("TESTING", "WTF_CSRF_ENABLED", "SESSION_COOKIE_SECURE")
    }
    flask_app.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SESSION_COOKIE_SECURE=False,
    )
    yield flask_app
    flask_app.config.update(previous)


@pytest.fixture
def client(app):
    test_client = app.test_client()
    token = uuid.uuid4().int
    test_client.environ_base["REMOTE_ADDR"] = (
        f"198.18.{(token >> 8) % 255}.{token % 255 or 1}"
    )
    return test_client


@pytest.fixture
def authenticate(client):
    def set_session(user_id=101, role="Client"):
        with client.session_transaction() as session:
            session["user_id"] = user_id
            session["role"] = role
        return client

    return set_session
