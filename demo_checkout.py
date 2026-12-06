
from flask import Blueprint, render_template, session

from database import get_custom_promo_codes

checkout_bp = Blueprint(
    "demo_checkout",
    __name__
)

MARKETING_CHANNELS = {
    "paid_social": "Paid Social",
    "influencer": "Influencer Marketing",
    "word_of_mouth": "Word of Mouth",
    "farmers_market": "Farmers Markets / Pop-ups"
}


@checkout_bp.route("/payment", methods=["GET"])
def payment_page():

    marketing_source = session.get("marketing_source", "")

    promo_code = session.get("promo_code", "")

    channel_name = MARKETING_CHANNELS.get(
        marketing_source,
        "Direct Visit"
    )

    custom_promotions = {
        item["code"]: {
            "type": "percentage",
            "value": int(item["percent"]),
            "channel": MARKETING_CHANNELS.get(
                item["channel"], item["channel"]
            )
        }
        for item in get_custom_promo_codes()
    }

    return render_template(
        "payment.html",
        custom_promotions=custom_promotions,
        marketing_source=marketing_source,
        channel_name=channel_name,
        promo_code=promo_code
    )
