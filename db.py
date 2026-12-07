import os
import pyodbc
from dotenv import load_dotenv

load_dotenv()


def get_connection():

    def odbc_bool(name, default):
        value = os.getenv(name, default).strip().lower()
        if value in {"1", "true", "yes", "on"}:
            return "yes"
        if value in {"0", "false", "no", "off"}:
            return "no"
        raise RuntimeError(f"{name} must be a boolean value")

    encrypt = odbc_bool("DB_ENCRYPT", "yes")
    trust_server_certificate = odbc_bool(
        "DB_TRUST_SERVER_CERTIFICATE", "yes"
    )

    connection_string = (
        f"DRIVER={{{os.getenv('DB_DRIVER')}}};"
        f"SERVER={os.getenv('DB_SERVER')};"
        f"DATABASE={os.getenv('DB_NAME')};"
        f"UID={os.getenv('DB_USER')};"
        f"PWD={os.getenv('DB_PASSWORD')};"
        f"Encrypt={encrypt};"
        f"TrustServerCertificate={trust_server_certificate};"
    )

    return pyodbc.connect(connection_string, timeout=5)
