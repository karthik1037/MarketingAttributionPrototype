
import os
from pathlib import Path
from threading import Lock

import gspread
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials

from database import get_connection


# Load environment variables
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets"
]

SYNC_LOCK = Lock()


# Google Sheets column headers
TOUCHPOINT_HEADERS = [
    "touchpoint_id",
    "visitor_id",
    "channel",
    "visited_at",
    "touchpoint_uuid"
]


ORDER_HEADERS = [
    "order_id",
    "visitor_id",
    "marketing_source",
    "promo_code",
    "subtotal",
    "discount_amount",
    "total_amount",
    "survey_source",
    "payment_method",
    "payment_status",
    "ordered_at",
    "customer_name",
    "customer_email",
    "customer_phone",
    "address_line1",
    "address_line2",
    "city",
    "state",
    "zip_code",
    "country",
    "order_uuid"
]



# Connect to Google spreadsheet
def get_spreadsheet():

    credentials_path = Path(
        os.environ["GOOGLE_CREDENTIALS_FILE"]
    ).expanduser()

    if not credentials_path.is_absolute():
        credentials_path = BASE_DIR / credentials_path

    credentials_path = credentials_path.resolve()

    credentials = Credentials.from_service_account_file(
        str(credentials_path),
        scopes=SCOPES
    )

    client = gspread.authorize(credentials)

    return client.open_by_key(
        os.environ["GOOGLE_SHEET_ID"]
    )


# Get or create a worksheet
def get_worksheet(
    name="Touchpoints",
    headers=None
):

    if headers is None:
        headers = TOUCHPOINT_HEADERS

    spreadsheet = get_spreadsheet()

    try:

        worksheet = spreadsheet.worksheet(name)

    except gspread.exceptions.WorksheetNotFound:

        worksheet = spreadsheet.add_worksheet(
            title=name,
            rows=1000,
            cols=len(headers)
        )

    existing_headers = worksheet.row_values(1)

    if not existing_headers:

        worksheet.update(
            range_name="A1",
            values=[headers]
        )

        worksheet.freeze(rows=1)

    elif name == "Orders" and existing_headers != headers:

        raise ValueError(
            "Orders worksheet headers do not match."
        )

    return worksheet


# Synchronize missing records
def sync_records(
    worksheet_name,
    headers,
    query
):

    with SYNC_LOCK:

        connection = get_connection()

        try:

            rows = connection.execute(
                query
            ).fetchall()

        finally:

            connection.close()

        worksheet = get_worksheet(
            worksheet_name,
            headers
        )

        # Read IDs already present in Google Sheets
        existing_ids = {
            str(value).strip()
            for value in worksheet.col_values(1)[1:]
            if value
        }

        new_rows = []

        for row in rows:

            record_id = str(row[0])

            if record_id not in existing_ids:

                values = [
                    "" if value is None else value
                    for value in row
                ]

                new_rows.append(values)

                existing_ids.add(record_id)

        if new_rows:

            worksheet.append_rows(
                new_rows,
                value_input_option="RAW"
            )

        return len(new_rows)


# Synchronize marketing touchpoints
def sync_touchpoints():

    with SYNC_LOCK:

        connection = get_connection()

        try:
            rows = connection.execute("""
                SELECT
                    touchpoint_id,
                    visitor_id,
                    channel,
                    visited_at,
                    touchpoint_uuid
                FROM touchpoints
                ORDER BY touchpoint_id
            """).fetchall()

        finally:
            connection.close()

        worksheet = get_worksheet(
            "Touchpoints",
            TOUCHPOINT_HEADERS
        )

        # Upgrade Google Sheets with UUID column
        headers = [
            value.strip().lower().replace(" ", "_")
            for value in worksheet.row_values(1)
        ]

        if headers == TOUCHPOINT_HEADERS[:4]:

            if worksheet.col_count < 5:
                worksheet.add_cols(
                    5 - worksheet.col_count
                )

            worksheet.update(
                range_name="E1",
                values=[["touchpoint_uuid"]]
            )

        elif headers != TOUCHPOINT_HEADERS:
            raise ValueError(
                "Unexpected Touchpoints worksheet headers."
            )

        sheet_rows = worksheet.get_all_values()

        existing_uuids = set()
        legacy_records = {}

        # Read existing Google Sheets records
        for row_number, row in enumerate(
            sheet_rows[1:], start=2
        ):

            if len(row) < 4:
                continue

            record_uuid = (
                row[4].strip()
                if len(row) > 4 else ""
            )

            if record_uuid:
                existing_uuids.add(record_uuid)

            else:
                record_key = tuple(
                    str(value).strip()
                    for value in row[:4]
                )

                legacy_records.setdefault(
                    record_key, []
                ).append(row_number)

        new_rows = []
        updates = []

        for row in rows:

            record_uuid = str(
                row["touchpoint_uuid"] or ""
            ).strip()

            if not record_uuid:
                raise ValueError(
                    "Touchpoint UUID is missing."
                )

            if record_uuid in existing_uuids:
                continue

            record_key = tuple(
                str(value).strip()
                for value in list(row)[:4]
            )

            # Match historical records
            if legacy_records.get(record_key):

                row_number = legacy_records[
                    record_key
                ].pop(0)

                updates.append({
                    "range": f"E{row_number}",
                    "values": [[record_uuid]]
                })

            else:

                new_rows.append(list(row))

            existing_uuids.add(record_uuid)

        # Assign UUIDs to matching historical rows
        if updates:
            worksheet.batch_update(
                updates,
                value_input_option="RAW"
            )

        # Upload missing touchpoints
        if new_rows:
            worksheet.append_rows(
                new_rows,
                value_input_option="RAW"
            )

        return len(new_rows)


# Synchronize completed orders

def sync_orders():

    with SYNC_LOCK:

        connection = get_connection()

        try:
            rows = connection.execute("""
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
                    ordered_at,
                    customer_name,
                    customer_email,
                    customer_phone,
                    address_line1,
                    address_line2,
                    city,
                    state,
                    zip_code,
                    country, order_uuid
                FROM orders
                ORDER BY order_id
            """).fetchall()

        finally:
            connection.close()

        spreadsheet = get_spreadsheet()

        try:
            worksheet = spreadsheet.worksheet("Orders")

        except gspread.exceptions.WorksheetNotFound:

            worksheet = spreadsheet.add_worksheet(
                title="Orders",
                rows=1000,
                cols=len(ORDER_HEADERS)
            )

        # Expand worksheet for the new columns
        if worksheet.col_count < len(ORDER_HEADERS):

            worksheet.add_cols(
                len(ORDER_HEADERS) - worksheet.col_count
            )

        # Check existing headers before migration
        existing_headers = [
            value.strip().lower().replace(" ", "_")
            for value in worksheet.row_values(1)
        ]

        old_headers = ORDER_HEADERS[:11]

        if not existing_headers:

            worksheet.update(
                range_name="A1:U1",
                values=[ORDER_HEADERS]
            )

        elif existing_headers == old_headers:

            # Add customer columns without deleting old orders
            worksheet.update(
                range_name="L1:U1",
                values=[ORDER_HEADERS[11:]]
            )

        elif existing_headers == ORDER_HEADERS[:20]:
            worksheet.update(range_name="U1", values=[["order_uuid"]])
        elif existing_headers != ORDER_HEADERS:

            raise ValueError(
                "Orders worksheet headers do not match."
            )

        worksheet.freeze(rows=1)

        sheet_rows = worksheet.get_all_values()
        existing = {r[20] for r in sheet_rows[1:] if len(r)>20 and r[20]}
        legacy = {(r[0], r[1], r[10]): i for i,r in enumerate(sheet_rows[1:],2) if len(r)>10 and (len(r)<=20 or not r[20])}
        new_rows, updates = [], []
        for row in rows:
            uid = row["order_uuid"]
            if not uid or uid in existing:
                continue
            key = (str(row["order_id"]), row["visitor_id"], row["ordered_at"])
            if key in legacy:
                updates.append({"range": f"U{legacy.pop(key)}", "values": [[uid]]})
            else:
                new_rows.append(["" if v is None else v for v in row])
            existing.add(uid)
        if updates:
            worksheet.batch_update(updates, value_input_option="RAW")
        if new_rows:
            worksheet.append_rows(new_rows, value_input_option="RAW")

        return len(new_rows)



# Manual synchronization
if __name__ == "__main__":

    touchpoint_count = sync_touchpoints()

    print(
        f"Successfully synced "
        f"{touchpoint_count} touchpoints."
    )

    order_count = sync_orders()

    print(
        f"Successfully synced "
        f"{order_count} orders."
    )
