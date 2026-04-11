"""
Extend invoice_series to support credit_note voucher type.

Adds a new row to invoice_series for credit notes with:
- voucher_type: 'credit_note'
- prefix: 'CN'
- format: CN-YYYY-00001
"""

from sqlalchemy import text


def up(conn) -> None:
    # Get the active financial year
    fy_result = conn.execute(text("""
        SELECT id FROM financial_years WHERE is_active = TRUE LIMIT 1
    """)).fetchone()
    
    fy_id = fy_result[0] if fy_result else 1
    
    # Insert credit_note series if not already present
    conn.execute(text("""
        INSERT INTO invoice_series (voucher_type, prefix, include_year, year_format, separator, next_sequence, pad_digits, financial_year_id)
        SELECT 'credit_note', 'CN', TRUE, 'YYYY', '-', 1, 5, :fy_id
        WHERE NOT EXISTS (
            SELECT 1 FROM invoice_series 
            WHERE voucher_type = 'credit_note' AND financial_year_id = :fy_id
        )
    """), {"fy_id": fy_id})


def down(conn) -> None:
    conn.execute(text("""
        DELETE FROM invoice_series WHERE voucher_type = 'credit_note'
    """))
