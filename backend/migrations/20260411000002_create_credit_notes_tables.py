"""
Create credit_notes and credit_note_items tables for the credit note feature.

Tables:
- credit_notes: Tracks issued credit notes with GST breakdown
- credit_note_items: Line items for each credit note
"""

from sqlalchemy import text


def up(conn) -> None:
    # Create credit_notes table
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS credit_notes (
            id                  SERIAL PRIMARY KEY,
            credit_note_number  VARCHAR NOT NULL UNIQUE,
            invoice_id          INTEGER NOT NULL REFERENCES invoices(id),
            buyer_id            INTEGER REFERENCES buyers(id),
            financial_year_id   INTEGER NOT NULL REFERENCES financial_years(id),
            created_by          INTEGER NOT NULL REFERENCES users(id),
            reason              TEXT,
            status              VARCHAR NOT NULL DEFAULT 'active',
            taxable_amount      NUMERIC(10, 2) NOT NULL DEFAULT 0,
            cgst_amount         NUMERIC(10, 2) NOT NULL DEFAULT 0,
            sgst_amount         NUMERIC(10, 2) NOT NULL DEFAULT 0,
            igst_amount         NUMERIC(10, 2) NOT NULL DEFAULT 0,
            total_amount        NUMERIC(10, 2) NOT NULL DEFAULT 0,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            cancelled_at        TIMESTAMPTZ
        )
    """))

    # Create credit_note_items table
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS credit_note_items (
            id              SERIAL PRIMARY KEY,
            credit_note_id  INTEGER NOT NULL REFERENCES credit_notes(id) ON DELETE CASCADE,
            product_id      INTEGER REFERENCES products(id),
            quantity        NUMERIC(10, 2) NOT NULL,
            unit_price      NUMERIC(10, 2) NOT NULL,
            rate            NUMERIC(10, 2),
            gst_rate        NUMERIC(5, 2) NOT NULL DEFAULT 0,
            taxable_amount  NUMERIC(10, 2) NOT NULL DEFAULT 0,
            tax_amount      NUMERIC(10, 2) NOT NULL DEFAULT 0,
            line_total      NUMERIC(10, 2) NOT NULL,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """))

    # Create indexes
    conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_credit_notes_invoice_id ON credit_notes(invoice_id)
    """))

    conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_credit_notes_buyer_id ON credit_notes(buyer_id)
    """))

    conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_credit_notes_status ON credit_notes(status)
    """))

    conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_credit_notes_financial_year_id ON credit_notes(financial_year_id)
    """))

    conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_credit_note_items_credit_note_id ON credit_note_items(credit_note_id)
    """))


def down(conn) -> None:
    conn.execute(text("DROP TABLE IF EXISTS credit_note_items"))
    conn.execute(text("DROP TABLE IF EXISTS credit_notes"))
