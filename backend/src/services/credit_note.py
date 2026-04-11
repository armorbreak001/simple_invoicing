from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy import text

from src.models.credit_note import CreditNote, CreditNoteItem
from src.models.invoice import Invoice, InvoiceItem
from src.models.product import Product
from src.models.buyer import Buyer
from src.schemas.credit_note import CreditNoteItemCreate


def _money(value: Decimal) -> Decimal:
    """Round monetary value to 2 decimal places using ROUND_HALF_UP."""
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _is_interstate_supply(company_gst: str | None, ledger_gst: str | None) -> bool:
    """Determine if supply is interstate by comparing state codes (first 2 chars) of GSTIN."""
    if not company_gst or not ledger_gst or len(company_gst) < 2 or len(ledger_gst) < 2:
        return False
    return company_gst[:2] != ledger_gst[:2]


def validate_credit_note(
    db: Session,
    invoice: Invoice,
    buyer_id: int,
    items: list[CreditNoteItemCreate],
) -> tuple[bool, str | None]:
    """
    Validate credit note creation.
    
    Returns: (is_valid, error_message)
    """
    # Check invoice is not cancelled
    if invoice.status == "cancelled":
        return False, "Cannot create credit note for a cancelled invoice"
    
    # Check buyer matches
    if invoice.ledger_id != buyer_id:
        return False, f"Buyer {buyer_id} does not match invoice buyer {invoice.ledger_id}"
    
    # Check each item
    for cn_item in items:
        # Find the original invoice item
        invoice_item = (
            db.query(InvoiceItem)
            .filter(
                InvoiceItem.invoice_id == invoice.id,
                InvoiceItem.product_id == cn_item.product_id,
            )
            .first()
        )
        
        if not invoice_item:
            return False, f"Product {cn_item.product_id} was not in the original invoice"
        
        # Check returned quantity doesn't exceed sold quantity
        if cn_item.quantity > invoice_item.quantity:
            return False, (
                f"Cannot return {cn_item.quantity} units of product {cn_item.product_id} "
                f"(only {invoice_item.quantity} were sold)"
            )
    
    return True, None


def calculate_credit_gst(
    db: Session,
    invoice: Invoice,
    items: list[CreditNoteItemCreate],
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    """
    Calculate GST for credit note based on proportional reversal of invoice items.
    
    Returns: (taxable_total, cgst_total, sgst_total, igst_total, total_amount)
    """
    interstate_supply = _is_interstate_supply(invoice.company_gst, invoice.ledger_gst)
    
    taxable_total = Decimal("0")
    cgst_total = Decimal("0")
    sgst_total = Decimal("0")
    igst_total = Decimal("0")
    
    for cn_item in items:
        # Get the original invoice item to calculate proportion
        invoice_item = (
            db.query(InvoiceItem)
            .filter(
                InvoiceItem.invoice_id == invoice.id,
                InvoiceItem.product_id == cn_item.product_id,
            )
            .first()
        )
        
        if not invoice_item:
            continue
        
        # For proportional calculation:
        # If customer is returning 2 out of 5 items, credit = (2/5) * original_item_total
        quantity_proportion = _money(Decimal(str(cn_item.quantity)) / Decimal(str(invoice_item.quantity)))
        
        # Calculate taxable amount proportionally
        item_taxable = _money(invoice_item.taxable_amount * quantity_proportion)
        
        # Calculate tax proportionally
        item_tax = _money(invoice_item.tax_amount * quantity_proportion)
        
        # Split into CGST/SGST/IGST
        if interstate_supply:
            item_cgst = Decimal("0")
            item_sgst = Decimal("0")
            item_igst = item_tax
        else:
            # Equal split (CGST = SGST)
            half_tax = _money(item_tax / Decimal("2"))
            item_cgst = half_tax
            item_sgst = _money(item_tax - half_tax)
            item_igst = Decimal("0")
        
        taxable_total += item_taxable
        cgst_total += item_cgst
        sgst_total += item_sgst
        igst_total += item_igst
    
    tax_total = _money(cgst_total + sgst_total + igst_total)
    total_amount = _money(taxable_total + tax_total)
    
    return taxable_total, cgst_total, sgst_total, igst_total, total_amount


def create_credit_note(
    db: Session,
    invoice_id: int,
    buyer_id: int,
    items: list[CreditNoteItemCreate],
    reason: Optional[str],
    created_by: int,
    credit_note_number: str,
    financial_year_id: int,
) -> CreditNote:
    """
    Create a credit note for the given invoice.
    
    Validates invoice and items, calculates proportional GST reversal,
    creates CreditNote and CreditNoteItem records, and updates invoice status.
    """
    # Fetch invoice
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise ValueError(f"Invoice {invoice_id} not found")
    
    # Validate
    is_valid, error_msg = validate_credit_note(db, invoice, buyer_id, items)
    if not is_valid:
        raise ValueError(error_msg)
    
    # Calculate GST
    taxable_total, cgst_total, sgst_total, igst_total, total_amount = calculate_credit_gst(db, invoice, items)
    
    # Create credit note
    credit_note = CreditNote(
        credit_note_number=credit_note_number,
        invoice_id=invoice_id,
        buyer_id=buyer_id,
        financial_year_id=financial_year_id,
        created_by=created_by,
        reason=reason,
        status="active",
        taxable_amount=taxable_total,
        cgst_amount=cgst_total,
        sgst_amount=sgst_total,
        igst_amount=igst_total,
        total_amount=total_amount,
    )
    
    db.add(credit_note)
    db.flush()  # Flush to get the credit_note.id
    
    # Create credit note items
    for cn_item in items:
        # Get invoice item to snapshot details
        invoice_item = (
            db.query(InvoiceItem)
            .filter(
                InvoiceItem.invoice_id == invoice_id,
                InvoiceItem.product_id == cn_item.product_id,
            )
            .first()
        )
        
        # Calculate item amounts proportionally
        quantity_proportion = _money(Decimal(str(cn_item.quantity)) / Decimal(str(invoice_item.quantity)))
        item_taxable = _money(invoice_item.taxable_amount * quantity_proportion)
        item_tax = _money(invoice_item.tax_amount * quantity_proportion)
        item_total = _money(item_taxable + item_tax)
        
        credit_note_item = CreditNoteItem(
            credit_note_id=credit_note.id,
            product_id=cn_item.product_id,
            quantity=cn_item.quantity,
            unit_price=cn_item.unit_price,
            rate=cn_item.unit_price,  # Store the unit price as rate
            gst_rate=cn_item.gst_rate,
            taxable_amount=item_taxable,
            tax_amount=item_tax,
            line_total=item_total,
        )
        db.add(credit_note_item)
    
    # Update invoice credit_status
    update_invoice_credit_status(db, invoice_id)
    
    db.commit()
    return credit_note


def update_invoice_credit_status(db: Session, invoice_id: int) -> None:
    """
    Update invoice credit_status based on total active credit notes.
    
    Statuses:
    - 'not_credited': No active credit notes
    - 'partially_credited': Active credit notes < invoice total_amount
    - 'fully_credited': Active credit notes >= invoice total_amount
    """
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        return
    
    # Calculate total credited amount from active credit notes
    result = db.execute(
        text("""
            SELECT COALESCE(SUM(total_amount), 0) as total_credited
            FROM credit_notes
            WHERE invoice_id = :invoice_id AND status = 'active'
        """),
        {"invoice_id": invoice_id}
    ).fetchone()
    
    total_credited = Decimal(str(result[0])) if result else Decimal("0")
    invoice_total = Decimal(str(invoice.total_amount))
    
    if total_credited <= Decimal("0"):
        invoice.credit_status = "not_credited"
    elif total_credited >= invoice_total:
        invoice.credit_status = "fully_credited"
    else:
        invoice.credit_status = "partially_credited"
    
    db.commit()


def cancel_credit_note(db: Session, credit_note_id: int) -> CreditNote:
    """
    Cancel a credit note and revert invoice status.
    """
    credit_note = db.query(CreditNote).filter(CreditNote.id == credit_note_id).first()
    if not credit_note:
        raise ValueError(f"Credit note {credit_note_id} not found")
    
    if credit_note.status == "cancelled":
        raise ValueError("Credit note is already cancelled")
    
    # Mark as cancelled
    credit_note.status = "cancelled"
    from datetime import datetime
    credit_note.cancelled_at = datetime.utcnow()
    
    db.add(credit_note)
    db.flush()
    
    # Update invoice status based on remaining active credit notes
    update_invoice_credit_status(db, credit_note.invoice_id)
    
    db.commit()
    return credit_note
