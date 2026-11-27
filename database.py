
import sqlite3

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
                FOREIGN KEY (visitor_id)
                    REFERENCES visitors(visitor_id)
            )
        """)


# Save marketing touchpoints
def save_visit(visitor_id, channel):
    with get_connection() as connection:

        connection.execute("""
            INSERT OR IGNORE INTO visitors (visitor_id)
            VALUES (?)
        """, (visitor_id,))

        connection.execute("""
            INSERT INTO touchpoints (visitor_id, channel)
            VALUES (?, ?)
        """, (visitor_id, channel))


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


# Save completed orders
def save_order(
    visitor_id,
    total_amount,
    survey_source=None,
    marketing_source=None,
    promo_code=None,
    subtotal=None,
    discount_amount=None,
    payment_method=None,
    payment_status=None
):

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
