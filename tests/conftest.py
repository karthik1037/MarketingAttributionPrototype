"""Test setup: every test runs against a throwaway SQLite file.

DATABASE_URL is forced empty BEFORE the app is imported, so the tests can
never connect to Supabase, even if a real .env file exists.
"""
import os
import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["DATABASE_URL"] = ""
os.environ["PRODUCTION"] = ""
os.environ["ADMIN_USERNAME"] = "test-admin"
os.environ["ADMIN_PASSWORD"] = "test-password"
os.environ["FLASK_SECRET_KEY"] = "test-secret"
# Set before anything imports database.py (test files import it at load time).
os.environ["DATABASE_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")


@pytest.fixture(scope="session")
def app():
    import database
    assert not os.environ.get("DATABASE_URL"), "tests must not use Supabase"
    assert database.DATABASE.endswith("test.db")

    import app as flask_app

    # Never call Google Sheets from tests.
    flask_app.sync_touchpoints = lambda: 0
    flask_app.sync_orders = lambda: 0
    flask_app.app.config["TESTING"] = True

    return flask_app.app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin(app):
    c = app.test_client()
    c.post("/admin/login", data={
        "username": "test-admin",
        "password": "test-password"
    })
    return c


@pytest.fixture
def csrf(admin):
    page = admin.get("/admin/dashboard").get_data(as_text=True)
    return re.search(r'name="csrf_token"\s+value="([^"]+)"', page).group(1)


def order_body(**changes):
    body = {
        "items": [{"name": "Smoked Habanero"}],
        "promo_code": "",
        "survey_source": "A creator or influencer",
        "customer_name": "Test Customer",
        "customer_email": "test@example.com",
        "customer_phone": "3145551234",
        "address_line1": "1 Main St",
        "city": "St Louis",
        "state": "MO",
        "zip_code": "63103",
        "country": "USA",
        "payment_method": "card",
    }
    body.update(changes)
    return body
