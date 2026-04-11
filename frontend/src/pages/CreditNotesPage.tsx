import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { X } from 'lucide-react';
import api, { getApiErrorMessage } from '../api/client';
import { createCreditNote, listCreditNotes, cancelCreditNote, type CreditNote, type CreditNoteCreate } from '../api/creditNotes';
import type { Invoice } from '../types/api';
import ConfirmDialog from '../components/ConfirmDialog';
import StatusToasts from '../components/StatusToasts';
import formatCurrency from '../utils/formatting';


type CreditNoteFormItem = {
  id: number;
  productId: string;
  quantity: string;
  unitPrice: string;
  gstRate: string;
};

function createItem(id: number, productId = '', unitPrice = '', gstRate = '18'): CreditNoteFormItem {
  return {
    id,
    productId,
    quantity: '1',
    unitPrice,
    gstRate,
  };
}

export default function CreditNotesPage() {
  const [searchParams] = useSearchParams();
  const invoiceIdParam = searchParams.get('invoice');
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [creditNotes, setCreditNotes] = useState<CreditNote[]>([]);
  const [selectedInvoiceId, setSelectedInvoiceId] = useState('');
  const [selectedInvoice, setSelectedInvoice] = useState<Invoice | null>(null);
  const [items, setItems] = useState<CreditNoteFormItem[]>([createItem(1)]);
  const [nextItemId, setNextItemId] = useState(2);
  const [reason, setReason] = useState('');
  const [creditNotePage, setCreditNotePage] = useState(1);
  const [creditNoteTotalPages, setCreditNoteTotalPages] = useState(1);
  const [creditNoteSearch, setCreditNoteSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [cancellingId, setCancellingId] = useState<number | null>(null);
  const [showCancelDialog, setShowCancelDialog] = useState(false);
  const [pendingCancelId, setPendingCancelId] = useState<number | null>(null);

  const activeCurrencyCode = 'INR';

  // Load invoices and products on mount
  useEffect(() => {
    void loadPageData();
  }, []);

  // Load credit notes when page or search changes
  useEffect(() => {
    void loadCreditNotes();
  }, [creditNotePage, creditNoteSearch]);

  // Handle invoice_id query parameter
  useEffect(() => {
    if (invoiceIdParam && invoices.length > 0) {
      const invoice = invoices.find((inv) => String(inv.id) === invoiceIdParam);
      if (invoice) {
        handleInvoiceChange(String(invoice.id));
      }
    }
  }, [invoiceIdParam, invoices]);

  async function loadPageData() {
    try {
      setLoading(true);
      const invoicesRes = await api.get<any>('/invoices/', { params: { page: 1, page_size: 500 } });
      setInvoices((invoicesRes.data.items || []).filter((inv: Invoice) => inv.status === 'active'));
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to load data'));
    } finally {
      setLoading(false);
    }
  }

  async function loadCreditNotes() {
    try {
      const res = await listCreditNotes(creditNotePage, 10);
      setCreditNotes(res.items);
      setCreditNoteTotalPages(res.total_pages);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to load credit notes'));
    }
  }

  function handleInvoiceChange(invoiceId: string) {
    setSelectedInvoiceId(invoiceId);
    setSelectedInvoice(invoiceId ? (invoices.find((inv) => String(inv.id) === invoiceId) || null) : null);
    setItems([createItem(1)]);
    setNextItemId(2);
  }

  function resetForm() {
    setSelectedInvoiceId('');
    setSelectedInvoice(null);
    setItems([createItem(1)]);
    setNextItemId(2);
    setReason('');
  }

  function addItem() {
    setItems([...items, createItem(nextItemId)]);
    setNextItemId(nextItemId + 1);
  }

  function removeItem(id: number) {
    setItems(items.filter((item) => item.id !== id));
  }

  function updateItem(id: number, field: keyof CreditNoteFormItem, value: string) {
    setItems(items.map((item) => (item.id === id ? { ...item, [field]: value } : item)));
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!selectedInvoice) {
      setError('Please select an invoice');
      return;
    }

    if (items.length === 0 || !items[0].productId) {
      setError('Please add at least one item');
      return;
    }

    try {
      setSubmitting(true);
      setError('');
      setSuccess('');

      const payload: CreditNoteCreate = {
        invoice_id: selectedInvoice.id,
        buyer_id: selectedInvoice.ledger_id || 0,
        items: items
          .filter((item) => item.productId)
          .map((item) => ({
            product_id: Number(item.productId),
            quantity: Number(item.quantity) || 1,
            unit_price: Number(item.unitPrice) || 0,
            gst_rate: Number(item.gstRate) || 18,
          })),
        reason: reason.trim() || undefined,
      };

      await createCreditNote(payload);
      setSuccess('Credit note created successfully');
      resetForm();
      await loadCreditNotes();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to create credit note'));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCancelCreditNote(creditNoteId: number) {
    try {
      setCancellingId(creditNoteId);
      setError('');
      setSuccess('');

      await cancelCreditNote(creditNoteId);
      setSuccess('Credit note cancelled successfully');
      await loadCreditNotes();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to cancel credit note'));
    } finally {
      setCancellingId(null);
      setShowCancelDialog(false);
      setPendingCancelId(null);
    }
  }

  // Calculate credit totals from selected items
  const creditTotals = selectedInvoice && items.some((i) => i.productId)
    ? items.reduce(
        (acc, item) => {
          if (!item.productId) return acc;
          const invoiceItem = selectedInvoice.items?.find(
            (ii) => ii.product_id === Number(item.productId),
          );
          if (!invoiceItem) return acc;

          const qty = Number(item.quantity) || 0;
          const proportion = qty / invoiceItem.quantity;
          const itemTaxable = invoiceItem.taxable_amount * proportion;
          const itemTax = invoiceItem.tax_amount * proportion;

          return {
            taxable: acc.taxable + itemTaxable,
            cgst: acc.cgst + (invoiceItem.gst_rate > 0 ? (itemTax / 2) * proportion : 0),
            sgst: acc.sgst + (invoiceItem.gst_rate > 0 ? (itemTax / 2) * proportion : 0),
            igst: acc.igst,
            total: acc.total + itemTaxable + itemTax,
          };
        },
        { taxable: 0, cgst: 0, sgst: 0, igst: 0, total: 0 },
      )
    : { taxable: 0, cgst: 0, sgst: 0, igst: 0, total: 0 };

  return (
    <div className="content-grid">
      <StatusToasts error={error} success={success} onClearError={() => setError('')} onClearSuccess={() => setSuccess('')} />

      {/* Left Panel: Form */}
      <article className="panel stack">
        <div className="panel__header">
          <div>
            <p className="eyebrow">Create credit note</p>
            <h2 className="nav-panel__title">Credit Note Entry</h2>
          </div>
          <div className="status-chip">Total {formatCurrency(creditTotals.total, activeCurrencyCode)}</div>
        </div>

        <form className="stack" onSubmit={handleSubmit}>
          <div className="field-grid">
            <div className="field">
              <label htmlFor="cn-invoice">Select invoice</label>
              <select
                id="cn-invoice"
                className="select"
                value={selectedInvoiceId}
                onChange={(e) => handleInvoiceChange(e.target.value)}
                required
              >
                <option value="">Choose invoice...</option>
                {invoices.map((inv) => (
                  <option key={inv.id} value={inv.id}>
                    {inv.invoice_number || `Invoice #${inv.id}`} - {inv.ledger_name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {selectedInvoice ? (
            <>
              <div className="summary-box">
                <p className="eyebrow">Original invoice</p>
                <p className="summary-box__value">{selectedInvoice.ledger_name}</p>
                <p className="muted-text">
                  {selectedInvoice.ledger_gst ? `GST: ${selectedInvoice.ledger_gst}` : 'No GST'} · 
                  Date: {new Date(selectedInvoice.invoice_date).toLocaleDateString()}
                </p>
                <p className="muted-text">
                  Taxable: {formatCurrency(selectedInvoice.taxable_amount, activeCurrencyCode)} · 
                  Tax: {formatCurrency(selectedInvoice.total_tax_amount, activeCurrencyCode)} · 
                  Total: {formatCurrency(selectedInvoice.total_amount, activeCurrencyCode)}
                </p>
              </div>

              <div className="stack">
                {items.map((item, index) => {
                  const invoiceItem = selectedInvoice.items?.find(
                    (ii) => ii.product_id === Number(item.productId),
                  );

                  return (
                    <div key={item.id} className="line-item">
                      <div className="field-grid">
                        <div className="field">
                          <label htmlFor={`cn-product-${item.id}`}>Line {index + 1}</label>
                          <select
                            id={`cn-product-${item.id}`}
                            className="select"
                            value={item.productId}
                            onChange={(e) => {
                              const prod = selectedInvoice.items?.find(
                                (ii) => String(ii.product_id) === e.target.value,
                              );
                              updateItem(item.id, 'productId', e.target.value);
                              if (prod) {
                                updateItem(item.id, 'unitPrice', String(prod.unit_price));
                                updateItem(item.id, 'gstRate', String(prod.gst_rate));
                              }
                            }}
                          >
                            <option value="">Select item...</option>
                            {selectedInvoice.items?.map((ii) => (
                              <option key={ii.id} value={ii.product_id}>
                                Product #{ii.product_id} (Sold: {ii.quantity})
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className="field">
                          <label htmlFor={`cn-qty-${item.id}`}>Return Qty</label>
                          <input
                            id={`cn-qty-${item.id}`}
                            className="input"
                            type="number"
                            min="0"
                            step="0.01"
                            max={invoiceItem?.quantity || 0}
                            value={item.quantity}
                            onChange={(e) => updateItem(item.id, 'quantity', e.target.value)}
                            placeholder="0"
                          />
                          {invoiceItem && Number(item.quantity) > invoiceItem.quantity ? (
                            <p className="field-warning">Exceeds sold quantity ({invoiceItem.quantity})</p>
                          ) : null}
                        </div>

                        <div className="field">
                          <label htmlFor={`cn-rate-${item.id}`}>Unit Price</label>
                          <input
                            id={`cn-rate-${item.id}`}
                            className="input"
                            type="number"
                            step="0.01"
                            min="0"
                            value={item.unitPrice}
                            onChange={(e) => updateItem(item.id, 'unitPrice', e.target.value)}
                            placeholder="0.00"
                            readOnly
                          />
                        </div>

                        <div className="field">
                          <label htmlFor={`cn-gst-${item.id}`}>GST Rate %</label>
                          <input
                            id={`cn-gst-${item.id}`}
                            className="input"
                            type="number"
                            step="0.01"
                            min="0"
                            value={item.gstRate}
                            onChange={(e) => updateItem(item.id, 'gstRate', e.target.value)}
                            placeholder="18"
                            readOnly
                          />
                        </div>

                        {items.length > 1 ? (
                          <div className="field">
                            <label>&nbsp;</label>
                            <button
                              type="button"
                              className="button button--danger button--icon"
                              onClick={() => removeItem(item.id)}
                              title="Remove line"
                              aria-label="Remove line"
                            >
                              <X size={16} />
                            </button>
                          </div>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>

              <button type="button" className="button button--secondary" onClick={addItem}>
                Add line item
              </button>

              <div className="field">
                <label htmlFor="cn-reason">Reason (optional)</label>
                <textarea
                  id="cn-reason"
                  className="input"
                  style={{ minHeight: '80px', resize: 'vertical' }}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="e.g., Customer return, Invoice correction, Post-sale discount"
                />
              </div>

              <div className="summary-box">
                <p className="eyebrow">Credit summary</p>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                  <div>
                    <p className="muted-text">Taxable</p>
                    <p className="summary-box__value">{formatCurrency(creditTotals.taxable, activeCurrencyCode)}</p>
                  </div>
                  <div>
                    <p className="muted-text">Tax</p>
                    <p className="summary-box__value">{formatCurrency(creditTotals.cgst + creditTotals.sgst + creditTotals.igst, activeCurrencyCode)}</p>
                  </div>
                  <div>
                    <p className="muted-text">CGST</p>
                    <p className="muted-text">{formatCurrency(creditTotals.cgst, activeCurrencyCode)}</p>
                  </div>
                  <div>
                    <p className="muted-text">SGST</p>
                    <p className="muted-text">{formatCurrency(creditTotals.sgst, activeCurrencyCode)}</p>
                  </div>
                  <div></div>
                  <div>
                    <p className="muted-text">IGST</p>
                    <p className="muted-text">{formatCurrency(creditTotals.igst, activeCurrencyCode)}</p>
                  </div>
                </div>
              </div>
            </>
          ) : null}

          <div style={{ display: 'flex', gap: '12px' }}>
            <button type="submit" className="button button--primary" disabled={submitting || !selectedInvoice}>
              {submitting ? 'Creating...' : 'Create Credit Note'}
            </button>
            {selectedInvoice ? (
              <button type="button" className="button button--secondary" onClick={resetForm}>
                Clear
              </button>
            ) : null}
          </div>
        </form>
      </article>

      {/* Right Panel: List */}
      <article className="panel stack">
        <div className="panel__header">
          <div>
            <p className="eyebrow">Credit notes</p>
            <h2 className="nav-panel__title">Issued Credit Notes</h2>
          </div>
          <div className="status-chip">
            {creditNotes.filter((cn) => cn.status === 'active').length} active
          </div>
        </div>

        <div className="field">
          <label htmlFor="cn-search">Search credit notes</label>
          <input
            id="cn-search"
            className="input"
            type="search"
            placeholder="Search by number or invoice..."
            value={creditNoteSearch}
            onChange={(e) => {
              setCreditNoteSearch(e.target.value);
              setCreditNotePage(1);
            }}
          />
        </div>

        {loading ? (
          <div className="empty-state">
            <p style={{ fontSize: '0.95rem' }}>Loading credit notes...</p>
          </div>
        ) : null}

        {!loading && creditNotes.length === 0 && !creditNoteSearch ? (
          <div className="empty-state">
            <p style={{ fontWeight: 600, marginBottom: '8px' }}>No credit notes yet</p>
            <p>Create your first credit note using the form above.</p>
          </div>
        ) : null}

        {!loading && creditNotes.length === 0 && creditNoteSearch ? (
          <div className="empty-state">
            <p style={{ fontSize: '0.95rem' }}>No credit notes match your search.</p>
          </div>
        ) : null}

        <div className="invoice-list">
          {creditNotes.map((cn) => (
            <div key={cn.id} className={`invoice-row invoice-row--${cn.status === 'active' ? 'sales' : 'purchase'}`}>
              <div className="invoice-row__main">
                <div className="invoice-row__header">
                  <div className="invoice-row__identity">
                    <strong className="invoice-row__ledger-name">{cn.credit_note_number}</strong>
                    <span className="invoice-row__invoice-id">Invoice #{cn.invoice_id}</span>
                  </div>
                  {cn.status === 'cancelled' ? (
                    <span className="invoice-type-badge" style={{ background: '#fee2e2', color: '#b91c1c' }}>
                      Cancelled
                    </span>
                  ) : (
                    <span className="invoice-type-badge invoice-type-badge--sales">Active</span>
                  )}
                </div>

                <div className="invoice-row__chips">
                  <span className="invoice-meta-chip">
                    {new Date(cn.created_at).toLocaleDateString()}
                  </span>
                  <span className="invoice-meta-chip">{cn.items?.length || 0} items</span>
                </div>

                {cn.reason ? <p className="invoice-row__items">{cn.reason}</p> : null}

                <div className="invoice-row__tax-grid">
                  <span>
                    Taxable: {formatCurrency(cn.taxable_amount, activeCurrencyCode)}
                  </span>
                  <span>
                    Tax: {formatCurrency(cn.cgst_amount + cn.sgst_amount + cn.igst_amount, activeCurrencyCode)}
                  </span>
                  <span>CGST: {formatCurrency(cn.cgst_amount, activeCurrencyCode)}</span>
                  <span>SGST: {formatCurrency(cn.sgst_amount, activeCurrencyCode)}</span>
                  <span>IGST: {formatCurrency(cn.igst_amount, activeCurrencyCode)}</span>
                </div>
              </div>

              <div className="invoice-row__aside">
                <div className="invoice-row__totals">
                  <span className="invoice-row__amount">Credit</span>
                  <span className="invoice-row__price">{formatCurrency(cn.total_amount, activeCurrencyCode)}</span>
                </div>

                {cn.status === 'active' ? (
                  <button
                    type="button"
                    className="button button--danger button--icon"
                    onClick={() => {
                      setPendingCancelId(cn.id);
                      setShowCancelDialog(true);
                    }}
                    disabled={cancellingId === cn.id}
                    title="Cancel credit note"
                    aria-label={`Cancel credit note ${cn.credit_note_number}`}
                  >
                    <X size={16} />
                  </button>
                ) : null}
              </div>
            </div>
          ))}
        </div>

        {creditNoteTotalPages > 1 ? (
          <div className="button-row" style={{ justifyContent: 'center', paddingTop: '8px' }}>
            <button
              type="button"
              className="button button--ghost"
              disabled={creditNotePage <= 1}
              onClick={() => setCreditNotePage((p) => p - 1)}
              title="Previous page"
              aria-label="Previous page"
            >
              Previous
            </button>
            <span className="muted-text" style={{ alignSelf: 'center' }}>
              Page {creditNotePage} of {creditNoteTotalPages}
            </span>
            <button
              type="button"
              className="button button--ghost"
              disabled={creditNotePage >= creditNoteTotalPages}
              onClick={() => setCreditNotePage((p) => p + 1)}
              title="Next page"
              aria-label="Next page"
            >
              Next
            </button>
          </div>
        ) : null}
      </article>

      {/* Cancel dialog */}
      {showCancelDialog ? (
        <ConfirmDialog
          title="Cancel Credit Note?"
          message="Are you sure you want to cancel this credit note? This cannot be undone."
          confirmText="Cancel Credit Note"
          onConfirm={() => {
            if (pendingCancelId) void handleCancelCreditNote(pendingCancelId);
          }}
          onCancel={() => {
            setShowCancelDialog(false);
            setPendingCancelId(null);
          }}
        />
      ) : null}
    </div>
  );
}
