import re

import pytest

from conftest import order_body
from database import get_connection

PROTECTED = [
    "/admin/dashboard",
    "/api/kpis",
    "/api/attribution",
    "/admin/export-excel",
]


def last_touchpoint():
    connection = get_connection()
    try:
        return tuple(connection.execute(
            "SELECT channel, utm_source, utm_medium, utm_campaign "
            "FROM touchpoints ORDER BY touchpoint_id DESC LIMIT 1"
        ).fetchone())
    finally:
        connection.close()


# ---------- public store ----------

def test_campaign_page_loads(client):
    assert client.get("/campaigns").status_code == 200


@pytest.mark.parametrize("source", [
    "paid_social", "influencer", "word_of_mouth", "farmers_market"
])
def test_original_campaign_links_work(client, source):
    assert client.get(f"/?utm_source={source}").status_code == 200
    assert last_touchpoint() == (source, None, None, None)


def test_direct_visit_goes_to_campaigns(client):
    assert client.get("/").status_code == 302


def test_tagged_link_records_all_tags(client):
    client.get(
        "/?utm_source=Instagram&utm_medium=paid_social"
        "&utm_campaign=Winter_Sauce"
    )
    assert last_touchpoint() == (
        "paid_social", "instagram", "paid_social", "winter_sauce"
    )


def test_friend_referral_link(client):
    client.get(
        "/?utm_source=friend_referral&utm_medium=referral"
        "&utm_campaign=family"
    )
    assert last_touchpoint() == (
        "word_of_mouth", "friend_referral", "referral", "family"
    )


def test_invalid_campaign_name_is_not_stored(client):
    client.get(
        "/?utm_source=facebook&utm_medium=paid_social"
        "&utm_campaign=<script>"
    )
    assert last_touchpoint()[3] == ""


@pytest.mark.parametrize("query", [
    "utm_source=instagram&utm_medium=referral",
    "utm_source=evil",
])
def test_bad_links_redirect(client, query):
    assert client.get(f"/?{query}").status_code == 302


# ---------- checkout ----------

def test_checkout_with_builtin_code(client):
    client.get("/?utm_source=paid_social")
    r = client.post("/checkout", json=order_body(promo_code="SOCIAL10"))
    data = r.get_json()
    assert r.status_code == 200
    assert (data["subtotal"], data["discount"], data["total"]) == (
        11.99, 1.2, 10.79
    )


def test_checkout_requires_a_visit(client):
    assert client.post("/checkout", json=order_body()).status_code == 400


def test_unknown_code_rejected(client):
    client.get("/?utm_source=paid_social")
    r = client.post("/checkout", json=order_body(promo_code="NOPE"))
    assert r.status_code == 400


def test_unknown_product_rejected(client):
    client.get("/?utm_source=paid_social")
    r = client.post("/checkout", json=order_body(items=[{"name": "Fake"}]))
    assert r.status_code == 400


# ---------- admin login ----------

@pytest.mark.parametrize("url", PROTECTED)
def test_admin_pages_are_locked(client, url):
    r = client.get(url)
    assert r.status_code == 302
    assert "/admin/login" in r.headers["Location"]


def test_wrong_password_rejected(client):
    r = client.post("/admin/login", data={
        "username": "test-admin", "password": "wrong"
    })
    assert "Invalid" in r.get_data(as_text=True)


@pytest.mark.parametrize("url", PROTECTED)
def test_admin_pages_open_after_login(admin, url):
    assert admin.get(url).status_code == 200


def test_logout_locks_again(admin, csrf):
    assert admin.post("/admin/logout", data={"csrf_token": csrf}).status_code == 302
    assert admin.get("/admin/dashboard").status_code == 302


# ---------- promo codes ----------

def create(admin, csrf, **fields):
    data = {"csrf_token": csrf, "code": "SUMMER15",
            "percent": "15", "channel": "influencer"}
    data.update(fields)
    return admin.post("/admin/promo-codes", data=data)


def test_promo_creation_needs_login(client):
    assert client.post("/admin/promo-codes", data={}).status_code == 302


def test_promo_creation_needs_csrf_token(admin):
    assert create(admin, "wrong").status_code == 403


@pytest.mark.parametrize("fields", [
    {"code": "bad code!"},
    {"percent": "0"},
    {"percent": "101"},
    {"percent": "abc"},
    {"channel": "nothing"},
    {"code": "SOCIAL10"},
])
def test_invalid_promo_rejected(admin, csrf, fields):
    create(admin, csrf, **fields)
    page = admin.get("/admin/dashboard").get_data(as_text=True)
    assert 'class="form-error"' in page and "created." not in page


def test_custom_promo_works_end_to_end(admin, csrf, client):
    r = create(admin, csrf, code="WINTER20", percent="20")
    assert r.status_code == 302

    page = admin.get("/admin/dashboard").get_data(as_text=True)
    assert "Code WINTER20 created." in page and "20% off" in page

    client.get("/?utm_source=influencer")
    assert "WINTER20" in client.get("/payment").get_data(as_text=True)

    order = client.post(
        "/checkout", json=order_body(promo_code="winter20")
    ).get_json()
    assert (order["discount"], order["total"]) == (2.4, 9.59)

    create(admin, csrf, code="WINTER20")
    assert "already exists" in admin.get(
        "/admin/dashboard"
    ).get_data(as_text=True)


# ---------- KPIs ----------

def test_dataset_kpis_match_the_slides(admin):
    d = admin.get("/api/kpis").get_json()
    assert d["evidence"]["E"] == 37 and d["evidence"]["P"] == 41
    assert d["evidence"]["value"] == 90.24
    assert (d["tracking"]["C"], d["tracking"]["D"]) == (858, 858)
    assert d["response"]["V"] == 27 and d["response"]["value"] == 65.85
    assert (d["conversion"]["P"], d["conversion"]["J"]) == (41, 1500)
    assert d["conversion"]["value"] == 2.73
    assert d["revenue"]["value"] == 1860.18
    assert (d["confidence"]["H"], d["confidence"]["value"]) == (26, 63.41)


def test_dataset_cost_view(admin):
    d = admin.get("/api/kpis").get_json()
    assert d["cost"]["value"] == 761.55
    assert d["cost"]["balance"] == 1098.63


def test_dataset_channel_filter(admin):
    d = admin.get("/api/kpis?channel=Influencer").get_json()
    assert d["conversion"]["P"] == 15 and d["revenue"]["value"] == 643.02


def test_empty_date_range_has_no_division_errors(admin):
    d = admin.get("/api/kpis?start=2030-01-01").get_json()
    assert d["conversion"]["value"] is None
    assert admin.get("/api/kpis?source=live&start=2030-01-01").status_code == 200


def test_live_kpis_count_tagged_orders(admin, client):
    client.get(
        "/?utm_source=tiktok&utm_medium=influencer&utm_campaign=creator_a"
    )
    client.post(
        "/checkout",
        json=order_body(survey_source="Google search"),
    )

    live = admin.get("/api/kpis?source=live").get_json()
    e, t = live["evidence"], live["tracking"]

    assert e["tagged"] >= 1
    assert e["E"] == e["tagged"] + e["responses"] - e["both"]
    assert t["C"] >= 1 and t["D"] >= t["C"]
    assert t["D"] == sum(
        p["complete"] + p["incomplete"] for p in t["platforms"]
    )
    # Not recorded on live orders yet
    assert live["confidence"] is None and live["cost"] is None
