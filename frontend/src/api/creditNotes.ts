import api from './client';

export type CreditNoteItem = {
  id: number;
  product_id: number;
  quantity: number;
  unit_price: number;
  rate: number | null;
  gst_rate: number;
  taxable_amount: number;
  tax_amount: number;
  line_total: number;
};

export type CreditNote = {
  id: number;
  credit_note_number: string;
  invoice_id: number;
  buyer_id: number | null;
  financial_year_id: number;
  reason: string | null;
  status: 'active' | 'cancelled';
  taxable_amount: number;
  cgst_amount: number;
  sgst_amount: number;
  igst_amount: number;
  total_amount: number;
  items: CreditNoteItem[];
  created_at: string;
  cancelled_at: string | null;
};

export type CreditNoteItemInput = {
  product_id: number;
  quantity: number;
  unit_price: number;
  gst_rate: number;
};

export type CreditNoteCreate = {
  invoice_id: number;
  buyer_id: number;
  items: CreditNoteItemInput[];
  reason?: string | null;
};

export type PaginatedCreditNotes = {
  items: CreditNote[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
};

/**
 * Create a new credit note
 */
export async function createCreditNote(data: CreditNoteCreate): Promise<CreditNote> {
  const response = await api.post<CreditNote>('/credit-notes', data);
  return response.data;
}

/**
 * List credit notes with pagination and filters
 */
export async function listCreditNotes(
  page: number = 1,
  pageSize: number = 10,
  invoiceId?: number,
  status?: string,
): Promise<PaginatedCreditNotes> {
  const params: Record<string, any> = {
    page,
    page_size: pageSize,
  };

  if (invoiceId !== undefined) {
    params.invoice_id = invoiceId;
  }

  if (status !== undefined) {
    params.status = status;
  }

  const response = await api.get<PaginatedCreditNotes>('/credit-notes', { params });
  return response.data;
}

/**
 * Get a specific credit note by ID
 */
export async function getCreditNote(id: number): Promise<CreditNote> {
  const response = await api.get<CreditNote>(`/credit-notes/${id}`);
  return response.data;
}

/**
 * Cancel a credit note
 */
export async function cancelCreditNote(id: number): Promise<CreditNote> {
  const response = await api.post<CreditNote>(`/credit-notes/${id}/cancel`);
  return response.data;
}
