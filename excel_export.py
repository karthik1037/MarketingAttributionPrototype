
from pathlib import Path
from datetime import datetime
import os
import tempfile

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference

from database import get_connection
from attribution import calculate_attribution, CHANNELS


BASE_DIR = Path(__file__).resolve().parent
EXPORT_DIR = BASE_DIR / "exports"
EXCEL_FILE = EXPORT_DIR / "Spend_and_Pray_Business_Report.xlsx"

CURRENCY = '"$"#,##0.00'
PERCENTAGE = "0.00%"

PROMOTIONS = {
    "SOCIAL10": ("Paid Social", "10%"),
    "CHELLE10": ("Influencer Marketing", "10%"),
    "FRIEND": ("Word of Mouth", "10%"),
    "MARKET5": ("Farmers Markets / Pop-ups", "$5")
}


# Format worksheets
def format_sheet(ws):

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    ws.sheet_view.showGridLines = False
    ws.row_dimensions[1].height = 30

    for cell in ws[1]:
        cell.font = Font(
            bold=True,
            color="FFFFFF",
            size=11
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="17365D"
        )

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )

    for row in ws.iter_rows(min_row=2):

        for cell in row:

            cell.alignment = Alignment(
                vertical="center"
            )

            if cell.row % 2 == 0:
                cell.fill = PatternFill(
                    fill_type="solid",
                    fgColor="EDF3F8"
                )

    for column in ws.columns:

        max_length = max(
            (
                len(str(cell.value))
                for cell in column
                if cell.value is not None
            ),
            default=0
        )

        letter = get_column_letter(
            column[0].column
        )

        ws.column_dimensions[letter].width = min(
            max(max_length + 4, 16),
            48
        )


# Write table data
def write_table(ws, headers, records):

    ws.append(headers)

    for record in records:
        ws.append([
            "" if value is None else value
            for value in record
        ])

    format_sheet(ws)


# Apply number formats
def format_columns(ws, columns, number_format):

    for column in columns:

        for row in range(2, ws.max_row + 1):

            ws.cell(
                row=row,
                column=column
            ).number_format = number_format


# Create Excel charts
def add_chart(
    target_ws,
    source_ws,
    title,
    min_col,
    max_col,
    anchor
):

    if source_ws.max_row < 2:
        return

    chart = BarChart()

    chart.type = "col"
    chart.style = 10
    chart.title = title
    chart.y_axis.title = "Revenue ($)"
    chart.x_axis.title = "Marketing Channel"

    data = Reference(
        source_ws,
        min_col=min_col,
        max_col=max_col,
        min_row=1,
        max_row=source_ws.max_row
    )

    categories = Reference(
        source_ws,
        min_col=1,
        min_row=2,
        max_row=source_ws.max_row
    )

    chart.add_data(
        data,
        titles_from_data=True
    )

    chart.set_categories(categories)

    chart.width = 25
    chart.height = 13

    target_ws.add_chart(chart, anchor)


# Generate complete Excel report
def export_workbook():

    EXPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = get_connection()

    try:

        visitors = connection.execute("""
            SELECT visitor_id, first_seen
            FROM visitors
            ORDER BY first_seen
        """).fetchall()

        touchpoints = connection.execute("""
            SELECT
                touchpoint_id,
                visitor_id,
                channel,
                visited_at,
                touchpoint_uuid
            FROM touchpoints
            ORDER BY visited_at, touchpoint_id
        """).fetchall()

        orders = connection.execute("""
            SELECT
                order_id,
                visitor_id,
                marketing_source,
                promo_code,
                subtotal,
                discount_amount,
                total_amount,
                survey_source,
                payment_method,
                payment_status,
                ordered_at
            FROM orders
            ORDER BY ordered_at, order_id
        """).fetchall()

    finally:
        connection.close()

    report = calculate_attribution()

    total_visitors = len(visitors)
    total_touchpoints = len(touchpoints)
    total_orders = len(orders)

    total_revenue = round(
        sum(float(row["total_amount"] or 0)
            for row in orders),
        2
    )

    total_discounts = round(
        sum(float(row["discount_amount"] or 0)
            for row in orders),
        2
    )

    unique_customers = len({
        row["visitor_id"]
        for row in orders
    })

    conversion_rate = (
        unique_customers / total_visitors
        if total_visitors else 0
    )

    average_order_value = (
        total_revenue / total_orders
        if total_orders else 0
    )

    coupon_orders = sum(
        1 for row in orders
        if row["promo_code"]
    )

    workbook = Workbook()

    # ==========================================
    # 1. EXECUTIVE SUMMARY
    # ==========================================

    summary = workbook.active
    summary.title = "Executive Summary"

    metrics = [
        ("Report Generated UTC",
         datetime.utcnow().isoformat(timespec="seconds")),
        ("Total Visitors", total_visitors),
        ("Total Touchpoints", total_touchpoints),
        ("Total Orders", total_orders),
        ("Unique Purchasing Visitors", unique_customers),
        ("Total Revenue", total_revenue),
        ("Recorded Discounts", total_discounts),
        ("Average Order Value", average_order_value),
        ("Visitor Conversion Rate", conversion_rate),
        ("Orders Using Coupons", coupon_orders),
        ("Attributed Orders", report["attributed_orders"]),
        ("Unattributed Revenue", report["unattributed_revenue"])
    ]

    write_table(
        summary,
        ["Metric", "Value"],
        metrics
    )

    for row in summary.iter_rows(min_row=2):

        metric = row[0].value

        if metric in {
            "Total Revenue",
            "Recorded Discounts",
            "Average Order Value",
            "Unattributed Revenue"
        }:
            row[1].number_format = CURRENCY

        elif metric == "Visitor Conversion Rate":
            row[1].number_format = PERCENTAGE

        row[1].font = Font(
            bold=True,
            color="17365D"
        )

    summary.column_dimensions["A"].width = 34
    summary.column_dimensions["B"].width = 28

    summary["A16"] = "Reporting Notes"
    summary["A16"].font = Font(bold=True)
    summary["A17"] = "All payments are simulated."
    summary["A18"] = "Source: local SQLite database."
    summary["A19"] = "Historical missing discounts are not included."
    summary["A20"] = "Visitors represent browser/session identities."

    # ==========================================
    # 2. VISITORS
    # ==========================================

    ws = workbook.create_sheet("Visitors")

    write_table(
        ws,
        ["Visitor ID", "First Seen"],
        visitors
    )

    # ==========================================
    # 3. TOUCHPOINTS
    # ==========================================

    ws = workbook.create_sheet("Touchpoints")

    write_table(
        ws,
        [
            "Touchpoint ID",
            "Visitor ID",
            "Channel",
            "Visited At",
            "Touchpoint UUID"
        ],
        touchpoints
    )

    # ==========================================
    # 4. ORDERS
    # ==========================================

    ws = workbook.create_sheet("Orders")

    write_table(
        ws,
        [
            "Order ID",
            "Visitor ID",
            "Marketing Source",
            "Promo Code",
            "Subtotal",
            "Discount Amount",
            "Total Revenue",
            "Survey Source",
            "Payment Method",
            "Payment Status",
            "Ordered At"
        ],
        orders
    )

    format_columns(ws, [5, 6, 7], CURRENCY)

    # ==========================================
    # 5. CHANNEL PERFORMANCE
    # ==========================================

    channel_ws = workbook.create_sheet(
        "Channel Performance"
    )

    channel_records = []

    channel_names = dict(CHANNELS)
    channel_names["direct"] = "Direct Visit"
    channel_names["unknown"] = "Unknown / Historical"

    def order_source(order):

        source = order["marketing_source"]

        if source in CHANNELS or source == "direct":
            return source

        return "unknown"

    for channel, name in channel_names.items():

        channel_touchpoints = [
            row for row in touchpoints
            if row["channel"] == channel
        ]

        channel_visitors = {
            row["visitor_id"]
            for row in channel_touchpoints
        }

        channel_orders = [
            row for row in orders
            if order_source(row) == channel
        ]

        channel_customers = {
            row["visitor_id"]
            for row in channel_orders
        }

        revenue = round(
            sum(float(row["total_amount"] or 0)
                for row in channel_orders),
            2
        )

        discounts = round(
            sum(float(row["discount_amount"] or 0)
                for row in channel_orders),
            2
        )

        converted_visitors = (
            channel_visitors & channel_customers
        )

        rate = (
            len(converted_visitors) / len(channel_visitors)
            if channel_visitors else None
        )

        channel_records.append([
            name,
            len(channel_touchpoints),
            len(channel_visitors),
            len(channel_orders),
            len(channel_customers),
            revenue,
            discounts,
            rate
        ])

    write_table(
        channel_ws,
        [
            "Channel",
            "Touchpoints",
            "Unique Campaign Visitors",
            "Orders by Source",
            "Purchasing Visitors",
            "Revenue by Source",
            "Recorded Discounts",
            "Campaign Visitor Conversion"
        ],
        channel_records
    )

    format_columns(channel_ws, [6, 7], CURRENCY)
    format_columns(channel_ws, [8], PERCENTAGE)

    # ==========================================
    # 6. ATTRIBUTION ANALYSIS
    # ==========================================

    attribution_ws = workbook.create_sheet(
        "Attribution Analysis"
    )

    attribution_records = []

    for row in report["channels"]:

        attribution_records.append([
            row["channel"],
            row["first_touch"],
            row["last_touch"],
            row["linear"]
        ])

    write_table(
        attribution_ws,
        [
            "Channel",
            "First Touch Revenue",
            "Last Touch Revenue",
            "Linear Revenue"
        ],
        attribution_records
    )

    format_columns(
        attribution_ws,
        [2, 3, 4],
        CURRENCY
    )

    # ==========================================
    # 7. COUPON PERFORMANCE
    # ==========================================

    coupon_ws = workbook.create_sheet(
        "Coupon Performance"
    )

    coupon_records = []

    coupon_codes = list(PROMOTIONS)

    coupon_codes.extend(sorted({
        row["promo_code"]
        for row in orders
        if row["promo_code"]
        and row["promo_code"] not in PROMOTIONS
    }))

    for code in coupon_codes:

        channel, offer = PROMOTIONS.get(
            code,
            ("Other", "Unknown")
        )

        matching_orders = [
            row for row in orders
            if row["promo_code"] == code
        ]

        usage = len(matching_orders)

        discounts = round(
            sum(float(row["discount_amount"] or 0)
                for row in matching_orders),
            2
        )

        revenue = round(
            sum(float(row["total_amount"] or 0)
                for row in matching_orders),
            2
        )

        average = (
            revenue / usage
            if usage else 0
        )

        coupon_records.append([
            code,
            channel,
            offer,
            usage,
            discounts,
            revenue,
            average
        ])

    write_table(
        coupon_ws,
        [
            "Coupon Code",
            "Associated Campaign",
            "Discount Offer",
            "Times Used",
            "Recorded Discounts",
            "Associated Revenue",
            "Average Order Value"
        ],
        coupon_records
    )

    format_columns(
        coupon_ws,
        [5, 6, 7],
        CURRENCY
    )

    # ==========================================
    # CHARTS
    # ==========================================

    add_chart(
        summary,
        channel_ws,
        "Revenue by Marketing Source",
        6,
        6,
        "D2"
    )

    add_chart(
        summary,
        attribution_ws,
        "Marketing Attribution Comparison",
        2,
        4,
        "D28"
    )

    add_chart(
        attribution_ws,
        attribution_ws,
        "First Touch vs Last Touch vs Linear",
        2,
        4,
        "A9"
    )

    # ==========================================
    # SAVE WORKBOOK SAFELY
    # ==========================================

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            suffix=".xlsx",
            dir=EXPORT_DIR,
            delete=False
        ) as temporary_file:

            temporary_path = Path(
                temporary_file.name
            )

        workbook.save(temporary_path)

        os.replace(
            temporary_path,
            EXCEL_FILE
        )

    except Exception:

        if temporary_path and temporary_path.exists():
            temporary_path.unlink()

        raise

    finally:
        workbook.close()

    return EXCEL_FILE
