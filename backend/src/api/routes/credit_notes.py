from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import text

from src.db.session import get_db
from src.models.user import User
from src.models.credit_note import CreditNote
from src.models.invoice import Invoice
from src.api.deps import get_current_user
from src.schemas.credit_note import CreditNoteCreate, CreditNoteOut, PaginatedCreditNoteOut
from src.services.credit_note import (
    create_credit_note as service_create_credit_note,
    cancel_credit_note as service_cancel_credit_note,
)
from src.services.series import generate_next_number
from src.services.financial_year import get_active_fy, get_fy_for_date

router = APIRouter()


@router.post("", response_model=CreditNoteOut, include_in_schema=False)
@router.post("/", response_model=CreditNoteOut)
def create_credit_note(
    payload: CreditNoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new credit note for an invoice."""
    try:
        # Fetch invoice
        invoice = db.query(Invoice).filter(Invoice.id == payload.invoice_id).first()
        if not invoice:
            raise HTTPException(status_code=404, detail=f"Invoice {payload.invoice_id} not found")
        
        # Get active FY for credit note numbering
        active_fy = get_active_fy(db)
        fy_id = active_fy.id if active_fy else None
        
        if not fy_id:
            raise HTTPException(status_code=400, detail="No active financial year configured")
        
        # Generate credit note number
        credit_note_number = generate_next_number(
            db,
            voucher_type="credit_note",
            financial_year_id=fy_id,
        )
        
        # Create credit note via service
        credit_note = service_create_credit_note(
            db=db,
            invoice_id=payload.invoice_id,
            buyer_id=payload.buyer_id,
            items=payload.items,
            reason=payload.reason,
            created_by=current_user.id,
            credit_note_number=credit_note_number,
            financial_year_id=fy_id,
        )
        
        db.refresh(credit_note)
        return CreditNoteOut.model_validate(credit_note)
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        print(f"Error creating credit note: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("", response_model=PaginatedCreditNoteOut, include_in_schema=False)
@router.get("/", response_model=PaginatedCreditNoteOut)
def list_credit_notes(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    invoice_id: int | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List credit notes with pagination and filters."""
    try:
        query = db.query(CreditNote)
        
        # Apply filters
        if invoice_id is not None:
            query = query.filter(CreditNote.invoice_id == invoice_id)
        
        if status is not None:
            query = query.filter(CreditNote.status == status)
        
        # Count total
        total = query.count()
        
        # Paginate
        offset = (page - 1) * page_size
        credit_notes = query.offset(offset).limit(page_size).all()
        
        # Calculate total pages
        total_pages = (total + page_size - 1) // page_size
        
        return PaginatedCreditNoteOut(
            items=[CreditNoteOut.model_validate(cn) for cn in credit_notes],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )
    
    except Exception as e:
        print(f"Error listing credit notes: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{credit_note_id}", response_model=CreditNoteOut)
def get_credit_note(
    credit_note_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a specific credit note by ID."""
    try:
        credit_note = db.query(CreditNote).filter(CreditNote.id == credit_note_id).first()
        
        if not credit_note:
            raise HTTPException(status_code=404, detail=f"Credit note {credit_note_id} not found")
        
        return CreditNoteOut.model_validate(credit_note)
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error fetching credit note: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{credit_note_id}/cancel", response_model=CreditNoteOut)
def cancel_credit_note(
    credit_note_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cancel an active credit note."""
    try:
        credit_note = db.query(CreditNote).filter(CreditNote.id == credit_note_id).first()
        
        if not credit_note:
            raise HTTPException(status_code=404, detail=f"Credit note {credit_note_id} not found")
        
        # Cancel via service
        cancelled_note = service_cancel_credit_note(db, credit_note_id)
        
        db.refresh(cancelled_note)
        return CreditNoteOut.model_validate(cancelled_note)
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        print(f"Error cancelling credit note: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
