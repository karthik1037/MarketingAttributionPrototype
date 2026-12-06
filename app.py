
import os
import re
import secrets
import uuid
from admin_auth import admin_bp, admin_required
from database import get_connection
from dotenv import load_dotenv
from flask import (
    Flask,
    render_template,
    request,
    session,
    jsonify,
    send_file,
    redirect,
    url_for,
    abort
)

from attribution import calculate_attribution
from kpis import calculate_kpis
from excel_export import export_workbook
from google_sheets import sync_touchpoints, sync_orders

from database import (
    initialize_database,
    initialize_orders,
    add_survey_column,
    add_customer_columns,
    add_evidence_tables,
    get_custom_promo_codes,
    create_promo_code,
    save_visit,
    save_order
)

from demo_checkout import checkout_bp

load_dotenv()

app = Flask(__name__)

if os.environ.get("PRODUCTION", "").lower() == "true" and not os.environ.get("FLASK_SECRET_KEY"):
    raise RuntimeError("FLASK_SECRET_KEY is required in production")

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "temporary-development-secret"
)



# Register payment routes once
app.register_blueprint(checkout_bp)

app.register_blueprint(admin_bp)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get(
        "PRODUCTION"
    ) == "true"
)


CHANNELS = {
    "paid_social": "Paid Social",
    "influencer": "Influencer Marketing",
    "word_of_mouth": "Word of Mouth",
    "farmers_market": "Farmers Markets / Pop-ups"
}
PROMOTIONS = {
    "paid_social": {
        "message": "Welcome from our social media ad!",
        "code": "SOCIAL10",
        "description": "10% off your first order"
    },
    "influencer": {
        "message": "Enjoy your exclusive creator offer!",
        "code": "CHELLE10",
        "description": "10% off your first order"
    },
    "farmers_market": {
        "message": "Thanks for visiting our farmers market!",
        "code": "MARKET5",
        "description": "$5 off your order"
    },
    "word_of_mouth": {
        "message": "Enjoy your exclusive friends and family offer!",
        "code": "FRIEND",
        "description": "10% off your first order"
    }
}

initialize_database()
initialize_orders()

add_survey_column()

add_customer_columns()

add_evidence_tables()


# Campaign links that carry platform, medium and campaign tags
SOCIAL_PLATFORMS = {"instagram", "facebook", "tiktok"}
TAG_PATTERN = re.compile(r"^[a-z0-9_-]{1,80}$")


def resolve_campaign(args):
    """Return (channel, utm_source, utm_medium, utm_campaign) or None."""

    source = args.get("utm_source", "").strip().lower()
    medium = args.get("utm_medium", "").strip().lower()
    campaign = args.get("utm_campaign", "").strip().lower()

    # Original links such as ?utm_source=paid_social
    if source in CHANNELS:
        return source, None, None, None

    if not TAG_PATTERN.match(campaign):
        campaign = ""

    # ?utm_source=instagram&utm_medium=paid_social&utm_campaign=...
    if source in SOCIAL_PLATFORMS and medium in ("paid_social", "influencer"):
        return medium, source, medium, campaign

    # ?utm_source=friend_referral&utm_medium=referral&utm_campaign=...
    if source == "friend_referral" and medium == "referral":
        return "word_of_mouth", source, medium, campaign

    return None


@app.route("/")
def home():

    campaign_info = resolve_campaign(request.args)

    # Direct visitors go to campaign selection
    if campaign_info is None:
        return redirect(url_for("campaigns"))

    source, utm_source, utm_medium, utm_campaign = campaign_info

    # Maintain customer identity
    if "visitor_id" not in session:
        session["visitor_id"] = str(uuid.uuid4())

    # Remember selected marketing campaign
    session["marketing_source"] = source
    session["promo_code"] = PROMOTIONS[source]["code"]

    channel = CHANNELS[source]
    promotion = PROMOTIONS[source]

    # Record marketing touchpoint
    save_visit(
        session["visitor_id"],
        source,
        utm_source,
        utm_medium,
        utm_campaign
    )

    # Automatically synchronize Google Sheets
    try:
        synced = sync_touchpoints()

        app.logger.info(
            "Google Sheets: %s new touchpoints synced",
            synced
        )

    except Exception:
        app.logger.exception(
            "Google Sheets sync failed. "
            "Visit remains saved in SQLite."
        )

    return render_template(
        "index.html",
        channel=channel,
        channels=CHANNELS,
        promotion=promotion
    )



PRODUCT_PRICES = {
    "Smoked Habanero": 1199,
    "Mango Scorpion": 1199,
    "Garlic Jalapeño": 1199,
    "Chipotle Honey": 1199,
    "3-Pack Sampler": 2999

    
}


DISCOUNT_CODES = {
    "SOCIAL10": {
        "type": "percentage",
        "value": 10,
        "channel": "paid_social"
    },
    "CHELLE10": {
        "type": "percentage",
        "value": 10,
        "channel": "influencer"
    },
    "FRIEND": {
        "type": "percentage",
        "value": 10,
        "channel": "word_of_mouth"
    },
    "MARKET5": {
        "type": "fixed",
        "value": 500,
        "channel": "farmers_market"
    }
}




@app.route("/checkout", methods=["POST"])
def checkout():

    visitor_id = session.get("visitor_id")

    if not visitor_id:
        return jsonify({
            "error": "Visit homepage before checkout."
        }), 400

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Invalid checkout request."
        }), 400

    items = data.get("items")

    survey_source = data.get("survey_source")

    promo_code = data.get("promo_code", "")

    if not isinstance(promo_code, str):
        return jsonify({
            "error": "Invalid discount code."
        }), 400

    promo_code = promo_code.strip().upper()

    marketing_source = session.get(
        "marketing_source", ""
    )

    ALLOWED_SURVEY_SOURCES = {
        "An Instagram or Facebook ad",
        "A creator or influencer",
        "A farmers market or pop-up",
        "A friend or family member",
        "Google search",
        "Other"
    }

    if (
        not isinstance(survey_source, str)
        or survey_source not in ALLOWED_SURVEY_SOURCES
    ):
        survey_source = None

    # Validate shopping cart
    if not isinstance(items, list) or not items:
        return jsonify({
            "error": "Cart is empty."
        }), 400

    if len(items) > 100:
        return jsonify({
            "error": "Too many items."
        }), 400

    # Calculate subtotal using server-side prices
    subtotal_cents = 0

    for item in items:

        if not isinstance(item, dict):
            return jsonify({
                "error": "Invalid cart item."
            }), 400

        product_name = item.get("name")

        if (
            not isinstance(product_name, str)
            or product_name not in PRODUCT_PRICES
        ):
            return jsonify({
                "error": "Unknown product."
            }), 400

        subtotal_cents += PRODUCT_PRICES[product_name]

    # Validate and calculate discount
    discount_cents = 0

    if promo_code:

        promotion = DISCOUNT_CODES.get(promo_code)

        if not promotion:
            for custom in get_custom_promo_codes():
                if custom["code"] == promo_code:
                    promotion = {
                        "type": "percentage",
                        "value": int(custom["percent"]),
                        "channel": custom["channel"]
                    }

        if not promotion:
            return jsonify({
                "error": "Invalid discount code."
            }), 400

        if promotion["type"] == "percentage":

            discount_cents = (
                subtotal_cents * promotion["value"] + 50
            ) // 100

        elif promotion["type"] == "fixed":

            discount_cents = min(
                subtotal_cents,
                promotion["value"]
            )

    # Calculate final order total
    total_cents = max(
        0,
        subtotal_cents - discount_cents
    )

    total_amount = total_cents / 100

    
    customer_fields = {
        "customer_name": 150,
        "customer_email": 254,
        "customer_phone": 40,
        "address_line1": 250,
        "address_line2": 150,
        "city": 100,
        "state": 100,
        "zip_code": 20,
        "country": 100
    }

    customer_details = {}

    for field, max_length in customer_fields.items():
        value = data.get(field, "")

        if not isinstance(value, str):
            return jsonify({
                "error": f"Invalid {field}."
            }), 400

        value = value.strip()

        if field != "address_line2" and not value:
            return jsonify({
                "error": f"{field.replace('_', ' ').title()} is required."
            }), 400

        if len(value) > max_length:
            return jsonify({
                "error": f"{field} is too long."
            }), 400

        customer_details[field] = value

    email = customer_details["customer_email"]

    if "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({
            "error": "Enter a valid email address."
        }), 400

    phone = customer_details["customer_phone"]

    if not 7 <= sum(char.isdigit() for char in phone) <= 15:
        return jsonify({
            "error": "Enter a valid phone number."
        }), 400

    payment_method = data.get("payment_method", "card")

    if payment_method not in ("card", "paypal"):
        return jsonify({
            "error": "Invalid payment method."
        }), 400

    
    order_id = save_order(
        visitor_id=visitor_id,
        total_amount=total_amount,
        survey_source=survey_source,
        marketing_source=marketing_source or "direct",
        promo_code=promo_code or None,
        subtotal=subtotal_cents / 100,
        discount_amount=discount_cents / 100,
        payment_method=payment_method,
        payment_status="simulated",
        **customer_details
    )



    try:
        synced_orders = sync_orders()

        app.logger.info(
            "Google Sheets: %s new orders synced",
            synced_orders
        )

    except Exception:
        app.logger.exception(
            "Google Sheets order sync failed. "
            "Order remains saved in SQLite."
        )

    # Return order confirmation
    return jsonify({
        "success": True,
        "order_id": order_id,
        "marketing_source": marketing_source,
        "promo_code": promo_code,
        "subtotal": subtotal_cents / 100,
        "discount": discount_cents / 100,
        "total": total_amount,
        "message": "Order placed successfully."
    })


@app.route("/campaigns")
def campaigns():
    return render_template(
        "campaigns.html",
        channels=CHANNELS,
        promotions=PROMOTIONS
    )



@app.route("/api/attribution")
@admin_required
def attribution_api():
    return jsonify(calculate_attribution())

@app.route("/api/kpis")
@admin_required
def kpi_api():
    return jsonify(calculate_kpis(
        source=request.args.get("source", "dataset"),
        channel=request.args.get("channel", ""),
        start=request.args.get("start", ""),
        end=request.args.get("end", "")
    ))


@app.route("/admin")
def admin_portal():

    if session.get("admin_authenticated"):
        return redirect(url_for("admin_dashboard"))

    return redirect(url_for("admin_auth.login"))



@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():

    connection = get_connection()

    try:
        visitors = connection.execute(
            "SELECT COUNT(*) FROM visitors"
        ).fetchone()[0]

        touchpoint_count = connection.execute(
            "SELECT COUNT(*) FROM touchpoints"
        ).fetchone()[0]

        customers = connection.execute("""
            SELECT COUNT(DISTINCT visitor_id)
            FROM orders
        """).fetchone()[0]

        orders = connection.execute("""
            SELECT *
            FROM orders
            ORDER BY order_id DESC
        """).fetchall()

        touchpoints = connection.execute("""
            SELECT *
            FROM touchpoints
            ORDER BY touchpoint_id DESC
        """).fetchall()

        coupon_rows = connection.execute("""
            SELECT
                promo_code,
                COUNT(*) AS usage_count,
                COALESCE(SUM(discount_amount), 0)
                    AS total_discount,
                COALESCE(SUM(total_amount), 0)
                    AS revenue
            FROM orders
            WHERE promo_code IS NOT NULL
              AND promo_code != ''
            GROUP BY promo_code
            ORDER BY usage_count DESC
        """).fetchall()

    finally:
        connection.close()

    conversion_rate = (
        round(customers / visitors * 100, 2)
        if visitors else 0
    )

    coupon_lookup = {
        row["promo_code"]: dict(row)
        for row in coupon_rows
    }

    coupons = []

    for code, promotion in DISCOUNT_CODES.items():

        row = coupon_lookup.get(code, {})

        coupons.append({
            "code": code,
            "channel": CHANNELS[promotion["channel"]],
            "offer": (
                f"{promotion['value']}% off"
                if promotion["type"] == "percentage"
                else f"${promotion['value'] / 100:.2f} off"
            ),
            "usage_count": row.get("usage_count", 0),
            "total_discount": row.get("total_discount", 0),
            "revenue": row.get("revenue", 0)
        })

    for custom in get_custom_promo_codes():

        row = coupon_lookup.get(custom["code"], {})

        coupons.append({
            "code": custom["code"],
            "channel": CHANNELS[custom["channel"]],
            "offer": f"{int(custom['percent'])}% off",
            "usage_count": row.get("usage_count", 0),
            "total_discount": row.get("total_discount", 0),
            "revenue": row.get("revenue", 0)
        })

    return render_template(
        "dashboard.html",
        visitors=visitors,
        touchpoint_count=touchpoint_count,
        customers=customers,
        conversion_rate=conversion_rate,
        orders=orders,
        touchpoints=touchpoints,
        coupons=coupons,
        channels=CHANNELS,
        promotions=PROMOTIONS,
        attribution=calculate_attribution(),
        promo_message=session.pop("promo_message", None),
        google_sheet_id=os.environ.get(
            "GOOGLE_SHEET_ID", ""
        )
    )



@app.route("/admin/promo-codes", methods=["POST"])
@admin_required
def create_promo():

    token = request.form.get("csrf_token", "")
    expected = session.get("admin_csrf", "")

    if not expected or not secrets.compare_digest(
        token.encode(), expected.encode()
    ):
        abort(403)

    code = request.form.get("code", "").strip().upper()
    channel = request.form.get("channel", "")

    try:
        percent = int(request.form.get("percent", ""))
    except ValueError:
        percent = 0

    existing = {c["code"] for c in get_custom_promo_codes()}

    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,29}", code):
        error = (
            "Use up to 30 letters, numbers, hyphens or "
            "underscores. Start with a letter or number."
        )
    elif channel not in CHANNELS:
        error = "Choose a promotion channel."
    elif not 1 <= percent <= 100:
        error = "Discount must be a whole number from 1 to 100."
    elif code in DISCOUNT_CODES or code in existing:
        error = "That code already exists. Choose another name."
    else:
        error = None

    if error is None:
        try:
            create_promo_code(code, percent, channel)
        except Exception:
            app.logger.exception("Could not save promo code")
            error = "Could not save the code. Try again."

    session["promo_message"] = (
        {"ok": False, "text": error}
        if error
        else {"ok": True, "text": f"Code {code} created."}
    )

    return redirect(url_for("admin_dashboard") + "#evidence")


@app.route("/admin/export-excel")
@admin_required
def download_excel():

    excel_path = export_workbook()

    return send_file(
        excel_path,
        as_attachment=True,
        download_name="Spend_and_Pray_Business_Report.xlsx"
    )


# Always keep this at the very bottom
if __name__ == "__main__":
    app.run(debug=True)

