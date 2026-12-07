import os
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask, render_template
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_wtf.csrf import CSRFProtect
from waitress import serve

from extensions import limiter

from auth import auth, role_required
from admin_users import admin_users
from admin_catalog import admin_catalog
from admin_profiles import admin_profiles

from project_management import (
    project_management,
    browse_projects
)

from proposal_management import proposal_management
from client_proposals import client_proposals
from assignment_management import assignment_management

from freelancer_management import (
    freelancer_management,
    browse_freelancers
)

from payment_management import payment_management
from review_management import review_management
from admin_reports import load_reports
from service_management import browse_services
from admin_projects import load_admin_projects
from client_management import client_management
from project_editing import project_editing


app = Flask(__name__)

load_dotenv()

def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"{name} must be a boolean value")


def positive_int_env(name, default):
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as error:
        raise RuntimeError(f"{name} must be a positive integer") from error
    if value <= 0:
        raise RuntimeError(f"{name} must be a positive integer")
    return value


app.config["SECRET_KEY"] = os.environ["SECRET_KEY"]
app.config["DEBUG"] = env_bool("FLASK_DEBUG", default=False)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = env_bool(
    "SESSION_COOKIE_SECURE", default=False
)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(
    minutes=positive_int_env("SESSION_LIFETIME_MINUTES", 30)
)
app.config["SESSION_REFRESH_EACH_REQUEST"] = True
app.config["RATELIMIT_STORAGE_URI"] = os.getenv(
    "RATELIMIT_STORAGE_URI", "memory://"
)
app.config["RATELIMIT_HEADERS_ENABLED"] = True

limiter.init_app(app)

try:
    trusted_proxy_count = int(os.getenv("TRUSTED_PROXY_COUNT", "0"))
except ValueError as error:
    raise RuntimeError("TRUSTED_PROXY_COUNT must be an integer") from error
if not 0 <= trusted_proxy_count <= 1_000:
    raise RuntimeError("TRUSTED_PROXY_COUNT must be between 0 and 1000")
if trusted_proxy_count:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=trusted_proxy_count)

csrf = CSRFProtect(app)


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault(
        "Referrer-Policy", "strict-origin-when-cross-origin"
    )
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; base-uri 'self'; object-src 'none'; "
        "frame-ancestors 'self'; form-action 'self'; img-src 'self' data:; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline'",
    )
    return response

app.register_blueprint(auth)
app.register_blueprint(admin_users)
app.register_blueprint(admin_catalog)
app.register_blueprint(admin_profiles)
app.register_blueprint(project_management)
app.register_blueprint(proposal_management)
app.register_blueprint(client_proposals)
app.register_blueprint(assignment_management)
app.register_blueprint(freelancer_management)
app.register_blueprint(payment_management)
app.register_blueprint(review_management)
app.register_blueprint(client_management)
app.register_blueprint(project_editing)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/projects")
def projects():
    return browse_projects()


@app.route("/freelancers")
def freelancers():
    return browse_freelancers()


@app.route("/services")
def services():
    return browse_services()


@app.route("/reports")
@role_required("Admin")
def reports():
    return load_reports()


@app.route("/admin/projects")
@role_required("Admin")
def admin_projects():
    return load_admin_projects()


@app.errorhandler(429)
def too_many_requests(_error):
    return (
        "Too many attempts. Please wait a little while before trying again.",
        429,
    )


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = positive_int_env("PORT", 5000)
    if app.config["DEBUG"]:
        app.run(host=host, port=port, debug=True)
    else:
        serve(app, host=host, port=port)
