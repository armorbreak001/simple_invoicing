from datetime import datetime
from pydantic import BaseModel
from typing import List, Optional


class CreditNoteItemCreate(BaseModel):
    product_id: int
    quantity: float
    unit_price: float
    gst_rate: float


class CreditNoteCreate(BaseModel):
    invoice_id: int
    buyer_id: int
    items: List[CreditNoteItemCreate]
    reason: Optional[str] = None


class CreditNoteItemOut(BaseModel):
    id: int
    product_id: int
    quantity: float
    unit_price: float
    rate: Optional[float] = None
    gst_rate: float
    taxable_amount: float
    tax_amount: float
    line_total: float

    class Config:
        from_attributes = True


class CreditNoteOut(BaseModel):
    id: int
    credit_note_number: str
    invoice_id: int
    buyer_id: Optional[int] = None
    financial_year_id: int
    reason: Optional[str] = None
    status: str
    taxable_amount: float
    cgst_amount: float
    sgst_amount: float
    igst_amount: float
    total_amount: float
    items: List[CreditNoteItemOut]
    created_at: datetime
    cancelled_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PaginatedCreditNoteOut(BaseModel):
    items: List[CreditNoteOut]
    total: int
    page: int
    page_size: int
    total_pages: int
