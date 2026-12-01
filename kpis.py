"""The six slide KPIs, calculated for Dataset 1 (synthetic) or live store data."""
import csv
from decimal import Decimal
from pathlib import Path

from database import get_connection

DATASET = Path(__file__).resolve().parent / "data" / "dataset1.csv"

CHANNELS = ["Paid Social", "Influencer", "Farmers Market", "Word of Mouth"]
PLATFORMS = ["Instagram", "Facebook", "TikTok"]

LIVE_CHANNELS = {
    "paid_social": "Paid Social",
    "influencer": "Influencer",
    "farmers_market": "Farmers Market",
    "word_of_mouth": "Word of Mouth",
}
LIVE_SURVEY = {
    "An Instagram or Facebook ad": "Paid Social",
    "A creator or influencer": "Influencer",
    "A farmers market or pop-up": "Farmers Market",
    "A friend or family member": "Word of Mouth",
}


def money(value):
    return Decimal(str(value or 0))


def percent(part, whole):
    return round(part / whole * 100, 2) if whole else None


def complete_tags(row):
    """KPI 2 rule: source matches platform, valid medium, campaign present."""
    platform = row["Campaign_Platform"]
    return (
        platform in PLATFORMS
        and row["UTM_Source"].strip().lower() == platform.lower()
        and row["UTM_Medium"].strip().lower() in ("paid_social", "influencer")
        and bool(row["UTM_Campaign"].strip())
    )


def dataset_records():
    with open(DATASET, newline="", encoding="utf-8-sig") as handle:
        rows = list({r["Journey_ID"]: r for r in csv.DictReader(handle)}.values())

    journeys = [{
        "channel": r["Marketing_Channel"],
        "date": r["Session_Date"][:10],
        "converted": r["Converted"] == "1",
        "platform": r["Campaign_Platform"],
        "tagged": complete_tags(r),
        "survey": r["Survey_Discovery_Channel"].strip(),
        "confidence": r["Attribution_Confidence"].strip(),
        "revenue": money(r["Net_Revenue_USD"]),
        "cost": money(r["Marketing_Cost_Allocated_USD"]),
    } for r in rows]

    return journeys, [j for j in journeys if j["converted"]]


def live_records():
    """A live journey is one visitor. A live purchase is one order."""
    connection = get_connection()
    try:
        visitors = connection.execute(
            "SELECT visitor_id, first_seen FROM visitors"
        ).fetchall()
        touchpoints = connection.execute(
            "SELECT visitor_id, channel FROM touchpoints "
            "ORDER BY visited_at, touchpoint_id"
        ).fetchall()
        orders = connection.execute(
            "SELECT visitor_id, total_amount, ordered_at, "
            "marketing_source, survey_source FROM orders"
        ).fetchall()
    finally:
        connection.close()

    latest_channel = {t["visitor_id"]: t["channel"] for t in touchpoints}
    buyers = {o["visitor_id"] for o in orders}

    journeys = [{
        "channel": LIVE_CHANNELS.get(latest_channel.get(v["visitor_id"]), "Unknown"),
        "date": str(v["first_seen"] or "")[:10],
        "converted": v["visitor_id"] in buyers,
    } for v in visitors]

    purchases = [{
        "channel": LIVE_CHANNELS.get(o["marketing_source"], "Unknown"),
        "date": str(o["ordered_at"] or "")[:10],
        "survey": LIVE_SURVEY.get(o["survey_source"], "No usable response"),
        "revenue": money(o["total_amount"]),
    } for o in orders]

    return journeys, purchases


def calculate_kpis(source="dataset", channel="", start="", end=""):
    live = source == "live"
    journeys, purchases = live_records() if live else dataset_records()

    def selected(record):
        return (
            (not channel or record["channel"] == channel)
            and (not start or record["date"] >= start)
            and (not end or record["date"] <= end)
        )

    journeys = [j for j in journeys if selected(j)]
    purchases = [p for p in purchases if selected(p)]

    J, P = len(journeys), len(purchases)
    converted = sum(j["converted"] for j in journeys)
    valid = sum(p["survey"] in CHANNELS for p in purchases)
    revenue = sum((p["revenue"] for p in purchases), Decimal("0"))

    survey_counts = {}
    for p in purchases:
        label = p["survey"] or "Blank"
        survey_counts[label] = survey_counts.get(label, 0) + 1

    shown = [channel] if channel else CHANNELS + (
        ["Unknown"] if live and any(
            r["channel"] == "Unknown" for r in journeys + purchases
        ) else []
    )
    by_channel = []
    for name in shown:
        group = [j for j in journeys if j["channel"] == name]
        by_channel.append({
            "channel": name,
            "journeys": len(group),
            "purchases": sum(j["converted"] for j in group),
            "conversion": percent(sum(j["converted"] for j in group), len(group)),
            "revenue": float(sum(
                (p["revenue"] for p in purchases if p["channel"] == name),
                Decimal("0")
            )),
            "cost": None if live else float(
                sum((j["cost"] for j in group), Decimal("0"))
            ),
        })

    months = {}
    for p in purchases:
        month = months.setdefault(p["date"][:7], [Decimal("0"), Decimal("0")])
        month[0] += p["revenue"]
    if not live:
        for j in journeys:
            months.setdefault(
                j["date"][:7], [Decimal("0"), Decimal("0")]
            )[1] += j["cost"]

    result = {
        "source": "live" if live else "dataset",
        "conversion": {"P": converted, "J": J, "value": percent(converted, J)},
        "revenue": {"value": float(revenue), "orders": P},
        "response": {"V": valid, "P": P, "value": percent(valid, P),
                     "breakdown": survey_counts},
        # Live data has no UTM medium/campaign, platform or confidence label.
        "evidence": None,
        "tracking": None,
        "confidence": None,
        "cost": None,
        "by_channel": by_channel,
        "monthly": [{
            "month": month,
            "revenue": float(values[0]),
            "cost": None if live else float(values[1]),
        } for month, values in sorted(months.items())],
    }

    if live:
        return result

    tagged = sum(p["tagged"] for p in purchases)
    both = sum(p["tagged"] and p["survey"] in CHANNELS for p in purchases)
    evidence = tagged + valid - both
    result["evidence"] = {
        "E": evidence, "P": P, "value": percent(evidence, P),
        "tagged": tagged, "responses": valid, "both": both,
        "neither": P - evidence,
    }

    digital = [j for j in journeys if j["platform"] in PLATFORMS]
    complete = sum(j["tagged"] for j in digital)
    result["tracking"] = {
        "C": complete, "D": len(digital),
        "value": percent(complete, len(digital)),
        "platforms": [{
            "platform": name,
            "complete": sum(j["tagged"] for j in digital if j["platform"] == name),
            "incomplete": sum(
                not j["tagged"] for j in digital if j["platform"] == name
            ),
        } for name in PLATFORMS],
    }

    labels = {"High": 0, "Medium": 0, "Low": 0, "Missing": 0}
    for p in purchases:
        label = p["confidence"] if p["confidence"] in labels else "Missing"
        labels[label] += 1
    result["confidence"] = {
        "H": labels["High"], "P": P,
        "value": percent(labels["High"], P), "breakdown": labels,
    }

    cost = sum((j["cost"] for j in journeys), Decimal("0"))
    result["cost"] = {"value": float(cost), "balance": float(revenue - cost)}

    return result
