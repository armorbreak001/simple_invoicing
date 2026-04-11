import pytest
from decimal import Decimal
from datetime import date
from sqlalchemy.orm import Session

from src.models.credit_note import CreditNote, CreditNoteItem
from src.models.invoice import Invoice
from src.models.buyer import Buyer
from src.models.financial_year import FinancialYear
from src.models.user import User
from src.schemas.credit_note import CreditNoteItemCreate
from src.services.credit_note import (
    validate_credit_note,
    calculate_credit_gst,
    create_credit_note,
    update_invoice_credit_status,
    cancel_credit_note,
    _is_interstate_supply,
)


class TestIsInterstateSupply:
    """Test interstate/intrastate determination logic."""
    
    def test_same_state_code_is_intrastate(self):
        """Same state code = intrastate (CGST + SGST)."""
        assert _is_interstate_supply(
            company_gst="27ABCDE1234F1Z5",  # State 27
            ledger_gst="27XYZPQ5678G2Z9"    # State 27
        ) is False
    
    def test_different_state_code_is_interstate(self):
        """Different state code = interstate (IGST)."""
        assert _is_interstate_supply(
            company_gst="27ABCDE1234F1Z5",  # State 27
            ledger_gst="09XYZPQ5678G2Z9"    # State 09
        ) is True
    
    def test_missing_gstin_returns_false(self):
        """Missing GSTIN defaults to intrastate (no tax)."""
        assert _is_interstate_supply(None, None) is False
        assert _is_interstate_supply("27ABCDE1234F1Z5", None) is False
        assert _is_interstate_supply(None, "27XYZPQ5678G2Z9") is False


class TestValidateCreditNote:
    """Test credit note validation logic."""
    
    def test_cancelled_invoice_blocks_credit_note(self, db_session, invoice):
        """Cannot create credit note for cancelled invoice."""
        invoice.status = "cancelled"
        db_session.add(invoice)
        db_session.commit()
        
        items = [CreditNoteItemCreate(product_id=1, quantity=1.0, unit_price=100.0, gst_rate=18.0)]
        is_valid, error = validate_credit_note(db_session, invoice, invoice.ledger_id, items)
        
        assert not is_valid
        assert "cancelled" in error.lower()
    
    def test_mismatched_buyer_blocks_credit_note(self, db_session, invoice):
        """Cannot create credit note if buyer doesn't match invoice."""
        items = [CreditNoteItemCreate(product_id=1, quantity=1.0, unit_price=100.0, gst_rate=18.0)]
        is_valid, error = validate_credit_note(db_session, invoice, buyer_id=999, items=items)
        
        assert not is_valid
        assert "does not match" in error.lower()
    
    def test_product_not_in_invoice_blocks_credit_note(self, db_session, invoice):
        """Cannot create credit note for product not in original invoice."""
        items = [CreditNoteItemCreate(
            product_id=999,  # Not in invoice
            quantity=1.0,
            unit_price=100.0,
            gst_rate=18.0
        )]
        is_valid, error = validate_credit_note(db_session, invoice, invoice.ledger_id, items)
        
        assert not is_valid
        assert "not in the original invoice" in error.lower()
    
    def test_return_qty_exceeds_sold_qty_blocks_credit_note(self, db_session, invoice):
        """Cannot return more items than were sold."""
        # Invoice has 1 item with qty 5
        items = [CreditNoteItemCreate(
            product_id=invoice.items[0].product_id,
            quantity=10.0,  # Exceeds sold qty (5)
            unit_price=invoice.items[0].unit_price,
            gst_rate=invoice.items[0].gst_rate
        )]
        is_valid, error = validate_credit_note(db_session, invoice, invoice.ledger_id, items)
        
        assert not is_valid
        assert "cannot return" in error.lower()


class TestCalculateCreditGST:
    """Test GST calculation for credit notes."""
    
    def test_partial_credit_gst_intrastate(self, db_session, invoice_intrastate):
        """Proportional GST reversal for partial credit (intrastate)."""
        # Original invoice was 10 items at 100 each = 1000 taxable, 18% = 180 tax (90 CGST, 90 SGST)
        # Return 2 items = 20% credit
        
        items = [CreditNoteItemCreate(
            product_id=invoice_intrastate.items[0].product_id,
            quantity=2.0,  # 2 out of 10
            unit_price=100.0,
            gst_rate=18.0
        )]
        
        taxable, cgst, sgst, igst, total = calculate_credit_gst(db_session, invoice_intrastate, items)
        
        # Should be 20% of original
        assert float(taxable) == pytest.approx(200.0, rel=0.01)  # 20% of 1000
        assert float(cgst) == pytest.approx(18.0, rel=0.01)      # 20% of 90
        assert float(sgst) == pytest.approx(18.0, rel=0.01)      # 20% of 90
        assert float(igst) == pytest.approx(0.0, rel=0.01)
        assert float(total) == pytest.approx(236.0, rel=0.01)    # 200 + 36
    
    def test_full_credit_gst_intrastate(self, db_session, invoice_intrastate):
        """Full GST reversal (intrastate)."""
        items = [CreditNoteItemCreate(
            product_id=invoice_intrastate.items[0].product_id,
            quantity=10.0,  # All items
            unit_price=100.0,
            gst_rate=18.0
        )]
        
        taxable, cgst, sgst, igst, total = calculate_credit_gst(db_session, invoice_intrastate, items)
        
        # Should be 100% of original
        assert float(taxable) == pytest.approx(1000.0, rel=0.01)
        assert float(cgst) == pytest.approx(90.0, rel=0.01)
        assert float(sgst) == pytest.approx(90.0, rel=0.01)
        assert float(igst) == pytest.approx(0.0, rel=0.01)
        assert float(total) == pytest.approx(1180.0, rel=0.01)
    
    def test_credit_gst_interstate(self, db_session, invoice_interstate):
        """GST reversal for interstate supply (IGST only)."""
        items = [CreditNoteItemCreate(
            product_id=invoice_interstate.items[0].product_id,
            quantity=5.0,
            unit_price=100.0,
            gst_rate=18.0
        )]
        
        taxable, cgst, sgst, igst, total = calculate_credit_gst(db_session, invoice_interstate, items)
        
        # 50% credit for 5 out of 10
        assert float(taxable) == pytest.approx(500.0, rel=0.01)
        assert float(cgst) == pytest.approx(0.0, rel=0.01)
        assert float(sgst) == pytest.approx(0.0, rel=0.01)
        assert float(igst) == pytest.approx(90.0, rel=0.01)
        assert float(total) == pytest.approx(590.0, rel=0.01)


class TestCreateCreditNote:
    """Test credit note creation."""
    
    def test_create_credit_note_success(self, db_session, invoice_intrastate):
        """Successfully create a credit note."""
        items = [CreditNoteItemCreate(
            product_id=invoice_intrastate.items[0].product_id,
            quantity=2.0,
            unit_price=100.0,
            gst_rate=18.0
        )]
        
        credit_note = create_credit_note(
            db=db_session,
            invoice_id=invoice_intrastate.id,
            buyer_id=invoice_intrastate.ledger_id,
            items=items,
            reason="Customer return",
            created_by=invoice_intrastate.created_by,
            credit_note_number="CN-2026-00001",
            financial_year_id=invoice_intrastate.financial_year_id,
        )
        
        assert credit_note.id is not None
        assert credit_note.credit_note_number == "CN-2026-00001"
        assert credit_note.status == "active"
        assert len(credit_note.items) == 1
        assert float(credit_note.total_amount) == pytest.approx(236.0, rel=0.01)
    
    def test_invoice_status_updated_to_partially_credited(self, db_session, invoice_intrastate):
        """Invoice status updates to partially_credited after credit note."""
        items = [CreditNoteItemCreate(
            product_id=invoice_intrastate.items[0].product_id,
            quantity=2.0,  # Partial credit
            unit_price=100.0,
            gst_rate=18.0
        )]
        
        create_credit_note(
            db=db_session,
            invoice_id=invoice_intrastate.id,
            buyer_id=invoice_intrastate.ledger_id,
            items=items,
            reason=None,
            created_by=invoice_intrastate.created_by,
            credit_note_number="CN-2026-00001",
            financial_year_id=invoice_intrastate.financial_year_id,
        )
        
        # Refresh and check status
        db_session.refresh(invoice_intrastate)
        assert invoice_intrastate.credit_status == "partially_credited"


class TestUpdateInvoiceCreditStatus:
    """Test invoice status updates."""
    
    def test_invoice_status_not_credited(self, db_session, invoice_intrastate):
        """Invoice without credit notes is 'not_credited'."""
        update_invoice_credit_status(db_session, invoice_intrastate.id)
        
        db_session.refresh(invoice_intrastate)
        assert invoice_intrastate.credit_status == "not_credited"
    
    def test_invoice_status_fully_credited(self, db_session, invoice_intrastate):
        """Invoice with full credit is 'fully_credited'."""
        items = [CreditNoteItemCreate(
            product_id=invoice_intrastate.items[0].product_id,
            quantity=10.0,  # Full credit
            unit_price=100.0,
            gst_rate=18.0
        )]
        
        create_credit_note(
            db=db_session,
            invoice_id=invoice_intrastate.id,
            buyer_id=invoice_intrastate.ledger_id,
            items=items,
            reason=None,
            created_by=invoice_intrastate.created_by,
            credit_note_number="CN-2026-00001",
            financial_year_id=invoice_intrastate.financial_year_id,
        )
        
        db_session.refresh(invoice_intrastate)
        assert invoice_intrastate.credit_status == "fully_credited"


class TestCancelCreditNote:
    """Test credit note cancellation."""
    
    def test_cancel_credit_note_success(self, db_session, invoice_intrastate):
        """Successfully cancel a credit note."""
        items = [CreditNoteItemCreate(
            product_id=invoice_intrastate.items[0].product_id,
            quantity=2.0,
            unit_price=100.0,
            gst_rate=18.0
        )]
        
        credit_note = create_credit_note(
            db=db_session,
            invoice_id=invoice_intrastate.id,
            buyer_id=invoice_intrastate.ledger_id,
            items=items,
            reason=None,
            created_by=invoice_intrastate.created_by,
            credit_note_number="CN-2026-00001",
            financial_year_id=invoice_intrastate.financial_year_id,
        )
        
        assert credit_note.status == "active"
        
        cancelled = cancel_credit_note(db_session, credit_note.id)
        
        assert cancelled.status == "cancelled"
        assert cancelled.cancelled_at is not None
    
    def test_cancel_reverts_invoice_status(self, db_session, invoice_intrastate):
        """Cancelling credit note reverts invoice status."""
        items = [CreditNoteItemCreate(
            product_id=invoice_intrastate.items[0].product_id,
            quantity=2.0,
            unit_price=100.0,
            gst_rate=18.0
        )]
        
        credit_note = create_credit_note(
            db=db_session,
            invoice_id=invoice_intrastate.id,
            buyer_id=invoice_intrastate.ledger_id,
            items=items,
            reason=None,
            created_by=invoice_intrastate.created_by,
            credit_note_number="CN-2026-00001",
            financial_year_id=invoice_intrastate.financial_year_id,
        )
        
        db_session.refresh(invoice_intrastate)
        assert invoice_intrastate.credit_status == "partially_credited"
        
        cancel_credit_note(db_session, credit_note.id)
        
        db_session.refresh(invoice_intrastate)
        assert invoice_intrastate.credit_status == "not_credited"


# ===== Fixtures =====

@pytest.fixture
def db_session():
    """Provide a test database session."""
    from src.db.database import SessionLocal
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def user(db_session: Session) -> User:
    """Create a test user."""
    user = User(email="test@example.com", password_hash="hashed", role="admin")
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture
def financial_year(db_session: Session) -> FinancialYear:
    """Create a test financial year."""
    fy = FinancialYear(
        label="2025-26",
        start_date=date(2025, 4, 1),
        end_date=date(2026, 3, 31),
        is_active=True,
    )
    db_session.add(fy)
    db_session.commit()
    return fy


@pytest.fixture
def buyer(db_session: Session) -> Buyer:
    """Create a test buyer (intrastate)."""
    buyer = Buyer(
        name="Test Buyer",
        address="123 Test St",
        gst="27ABCDE1234F1Z5",  # State 27
        phone_number="1234567890",
    )
    db_session.add(buyer)
    db_session.commit()
    return buyer


@pytest.fixture
def buyer_interstate(db_session: Session) -> Buyer:
    """Create a test buyer (interstate)."""
    buyer = Buyer(
        name="Interstate Buyer",
        address="456 State St",
        gst="09XYZPQ5678G2Z9",  # State 09 (different from company)
        phone_number="9876543210",
    )
    db_session.add(buyer)
    db_session.commit()
    return buyer


@pytest.fixture
def invoice(db_session: Session, user: User, financial_year: FinancialYear, buyer: Buyer) -> Invoice:
    """Create a test invoice (intrastate, 10 items @ 100 each)."""
    from src.models.invoice_item import InvoiceItem
    from src.models.product import Product
    
    # Create a test product
    product = Product(
        name="Test Product",
        price=100.0,
        gst_rate=18.0,
        hsn_sac="1234",
    )
    db_session.add(product)
    db_session.flush()
    
    # Create invoice
    invoice = Invoice(
        invoice_number="INV-2025-00001",
        ledger_id=buyer.id,
        ledger_name=buyer.name,
        ledger_address=buyer.address,
        ledger_gst=buyer.gst,
        ledger_phone=buyer.phone_number,
        company_gst="27PQRSTU9012V3Z4",  # Same state as buyer
        voucher_type="sales",
        status="active",
        created_by=user.id,
        taxable_amount=1000.0,  # 10 * 100
        total_tax_amount=180.0,  # 18% of 1000
        cgst_amount=90.0,
        sgst_amount=90.0,
        igst_amount=0.0,
        total_amount=1180.0,
        financial_year_id=financial_year.id,
    )
    db_session.add(invoice)
    db_session.flush()
    
    # Add invoice item
    item = InvoiceItem(
        invoice_id=invoice.id,
        product_id=product.id,
        quantity=10,
        unit_price=100.0,
        gst_rate=18.0,
        taxable_amount=1000.0,
        tax_amount=180.0,
        line_total=1180.0,
    )
    db_session.add(item)
    db_session.commit()
    
    return invoice


@pytest.fixture
def invoice_intrastate(db_session: Session, user: User, financial_year: FinancialYear, buyer: Buyer) -> Invoice:
    """Alias for invoice fixture (intrastate)."""
    return invoice(db_session, user, financial_year, buyer)


@pytest.fixture
def invoice_interstate(db_session: Session, user: User, financial_year: FinancialYear, buyer_interstate: Buyer) -> Invoice:
    """Create a test invoice (interstate, 10 items @ 100 each)."""
    from src.models.invoice_item import InvoiceItem
    from src.models.product import Product
    
    # Create a test product
    product = Product(
        name="Test Product Interstate",
        price=100.0,
        gst_rate=18.0,
        hsn_sac="1234",
    )
    db_session.add(product)
    db_session.flush()
    
    # Create invoice
    invoice = Invoice(
        invoice_number="INV-2025-00002",
        ledger_id=buyer_interstate.id,
        ledger_name=buyer_interstate.name,
        ledger_address=buyer_interstate.address,
        ledger_gst=buyer_interstate.gst,  # State 09
        ledger_phone=buyer_interstate.phone_number,
        company_gst="27PQRSTU9012V3Z4",  # State 27 (different)
        voucher_type="sales",
        status="active",
        created_by=user.id,
        taxable_amount=1000.0,
        total_tax_amount=180.0,  # All IGST
        cgst_amount=0.0,
        sgst_amount=0.0,
        igst_amount=180.0,
        total_amount=1180.0,
        financial_year_id=financial_year.id,
    )
    db_session.add(invoice)
    db_session.flush()
    
    # Add invoice item
    item = InvoiceItem(
        invoice_id=invoice.id,
        product_id=product.id,
        quantity=10,
        unit_price=100.0,
        gst_rate=18.0,
        taxable_amount=1000.0,
        tax_amount=180.0,
        line_total=1180.0,
    )
    db_session.add(item)
    db_session.commit()
    
    return invoice
