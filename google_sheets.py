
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
    "visited_at"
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
    "ordered_at"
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

    return sync_records(
        "Touchpoints",
        TOUCHPOINT_HEADERS,
        """
        SELECT
            touchpoint_id,
            visitor_id,
            channel,
            visited_at
        FROM touchpoints
        ORDER BY touchpoint_id
        """
    )


# Synchronize completed orders
def sync_orders():

    return sync_records(
        "Orders",
        ORDER_HEADERS,
        """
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
        ORDER BY order_id
        """
    )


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
