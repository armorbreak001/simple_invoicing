"""
Add credit_status column to invoices table.

Tracks whether an invoice has been fully credited, partially credited, or not credited.
Values: 'not_credited' (default), 'partially_credited', 'fully_credited'
"""

from sqlalchemy import text


def up(conn) -> None:
    conn.execute(text("""
        ALTER TABLE invoices 
            ADD COLUMN IF NOT EXISTS credit_status VARCHAR DEFAULT 'not_credited'
    """))

    conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_invoices_credit_status ON invoices(credit_status)
    """))


def down(conn) -> None:
    conn.execute(text("DROP INDEX IF EXISTS idx_invoices_credit_status"))
    conn.execute(text("ALTER TABLE invoices DROP COLUMN IF EXISTS credit_status"))
