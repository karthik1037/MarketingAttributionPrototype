
import sqlite3
import uuid

DATABASE = "marketing.db"


def get_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# Initialize visitor and touchpoint tables
def initialize_database():
    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS visitors (
                visitor_id TEXT PRIMARY KEY,
                first_seen TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS touchpoints (
                touchpoint_id INTEGER PRIMARY KEY AUTOINCREMENT,
                visitor_id TEXT NOT NULL,
                channel TEXT NOT NULL,
                visited_at TEXT DEFAULT CURRENT_TIMESTAMP,
                touchpoint_uuid TEXT,
                FOREIGN KEY (visitor_id)
                    REFERENCES visitors(visitor_id)
            )
        """)

        # Check existing columns
        existing_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(touchpoints)"
            )
        }

        # Upgrade existing database
        if "touchpoint_uuid" not in existing_columns:
            connection.execute("""
                ALTER TABLE touchpoints
                ADD COLUMN touchpoint_uuid TEXT
            """)

        # Assign UUIDs to existing touchpoints
        existing_touchpoints = connection.execute("""
            SELECT touchpoint_id
            FROM touchpoints
            WHERE touchpoint_uuid IS NULL
               OR touchpoint_uuid = ''
        """).fetchall()

        for row in existing_touchpoints:
            connection.execute("""
                UPDATE touchpoints
                SET touchpoint_uuid = ?
                WHERE touchpoint_id = ?
            """, (
                str(uuid.uuid4()),
                row["touchpoint_id"]
            ))

        # Prevent duplicate UUIDs
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_touchpoint_uuid
            ON touchpoints(touchpoint_uuid)
        """)
# Save marketing touchpoints
def save_visit(visitor_id, channel):

    touchpoint_uuid = str(uuid.uuid4())

    with get_connection() as connection:

        connection.execute("""
            INSERT OR IGNORE INTO visitors (visitor_id)
            VALUES (?)
        """, (visitor_id,))

        connection.execute("""
            INSERT INTO touchpoints (
                visitor_id,
                channel,
                touchpoint_uuid
            )
            VALUES (?, ?, ?)
        """, (
            visitor_id,
            channel,
            touchpoint_uuid
        ))


# Initialize orders table
def initialize_orders():
    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id INTEGER PRIMARY KEY AUTOINCREMENT,
                visitor_id TEXT NOT NULL,
                total_amount REAL NOT NULL,
                ordered_at TEXT DEFAULT CURRENT_TIMESTAMP,
                survey_source TEXT,
                marketing_source TEXT,
                promo_code TEXT,
                subtotal REAL,
                discount_amount REAL,
                payment_method TEXT,
                payment_status TEXT,
                FOREIGN KEY (visitor_id)
                    REFERENCES visitors(visitor_id)
            )
        """)


# Upgrade existing database without deleting old orders
def add_survey_column():

    new_columns = {
        "survey_source": "TEXT",
        "marketing_source": "TEXT",
        "promo_code": "TEXT",
        "subtotal": "REAL",
        "discount_amount": "REAL",
        "payment_method": "TEXT",
        "payment_status": "TEXT"
    }

    with get_connection() as connection:

        existing_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(orders)"
            )
        }

        for column, column_type in new_columns.items():

            if column not in existing_columns:

                connection.execute(
                    f"ALTER TABLE orders "
                    f"ADD COLUMN {column} {column_type}"
                )



def save_order(
    visitor_id,
    total_amount,
    survey_source=None,
    marketing_source=None,
    promo_code=None,
    subtotal=None,
    discount_amount=None,
    payment_method=None,
    payment_status=None,
    customer_name=None,
    customer_email=None,
    customer_phone=None,
    address_line1=None,
    address_line2=None,
    city=None,
    state=None,
    zip_code=None,
    country=None
):
    connection = get_connection()

    try:
        connection.execute(
            "INSERT OR IGNORE INTO visitors (visitor_id) VALUES (?)",
            (visitor_id,)
        )

        cursor = connection.execute("""
            INSERT INTO orders (
                visitor_id,
                total_amount,
                survey_source,
                marketing_source,
                promo_code,
                subtotal,
                discount_amount,
                payment_method,
                payment_status,
                customer_name,
                customer_email,
                customer_phone,
                address_line1,
                address_line2,
                city,
                state,
                zip_code,
                country
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
        """, (
            visitor_id,
            total_amount,
            survey_source,
            marketing_source,
            promo_code,
            subtotal,
            discount_amount,
            payment_method,
            payment_status,
            customer_name,
            customer_email,
            customer_phone,
            address_line1,
            address_line2,
            city,
            state,
            zip_code,
            country
        ))

        connection.commit()

        return cursor.lastrowid

    finally:
        connection.close()


    with get_connection() as connection:

        # Ensure visitor exists, including direct visitors
        connection.execute("""
            INSERT OR IGNORE INTO visitors (visitor_id)
            VALUES (?)
        """, (visitor_id,))

        cursor = connection.execute("""
            INSERT INTO orders (
                visitor_id,
                total_amount,
                survey_source,
                marketing_source,
                promo_code,
                subtotal,
                discount_amount,
                payment_method,
                payment_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            visitor_id,
            total_amount,
            survey_source,
            marketing_source,
            promo_code,
            subtotal,
            discount_amount,
            payment_method,
            payment_status
        ))

        return cursor.lastrowid
    
def add_customer_columns():
    new_columns = {
        "customer_name": "TEXT",
        "customer_email": "TEXT",
        "customer_phone": "TEXT",
        "address_line1": "TEXT",
        "address_line2": "TEXT",
        "city": "TEXT",
        "state": "TEXT",
        "zip_code": "TEXT",
        "country": "TEXT"
    }

    connection = get_connection()

    try:
        existing_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(orders)"
            )
        }

        for column, column_type in new_columns.items():

            if column not in existing_columns:

                connection.execute(
                    f"ALTER TABLE orders "
                    f"ADD COLUMN {column} {column_type}"
                )

                print(f"Added column: {column}")

        connection.commit()

        print("Customer information columns are ready.")

    finally:
        connection.close()

