import { test, expect, expectSuccess, uniqueSku, uniqueGstin, selectComboboxOption } from './fixtures';

test.describe('Credit Notes', () => {
  /**
   * Helper: set up a sales invoice ready for crediting.
   * Returns { invoiceNumber, ledgerName, sku, productName }.
   */
  async function seedInvoiceForCreditNote(page: import('@playwright/test').Page) {
    const sku = uniqueSku();
    const productName = `CN-Prod ${sku}`;
    const ledgerName = `CN-Ledger-${Date.now().toString(36)}`;

    // 1. Create product
    await page.click('[href="/products"]');
    await page.fill('#sku', sku);
    await page.fill('#name', productName);
    await page.fill('#price', '1000');
    await page.fill('#gst-rate', '18');
    await page.click('button:has-text("Create product")');
    await expectSuccess(page, 'Product created');

    // 2. Add inventory
    await page.click('[href="/inventory"]');
    await page.waitForTimeout(500);
    await selectComboboxOption(page, 'inventory-product', sku);
    await page.fill('#inventory-quantity', '100');
    await page.click('button:has-text("Apply adjustment")');
    await expectSuccess(page, 'Inventory updated');

    // 3. Create ledger (customer)
    await page.click('[href="/ledgers"]');
    await page.click('button:has-text("Create ledger")');
    await page.fill('#ledger-name', ledgerName);
    await page.fill('#ledger-address', '123 Credit Lane');
    await page.fill('#ledger-gst', uniqueGstin());
    await page.fill('#ledger-phone', '+91 9999999999');
    await page.click('button:has-text("Create ledger")');
    await expectSuccess(page, 'Ledger created');

    // 4. Create a sales invoice
    await page.click('[href="/invoices"]');
    await page.waitForTimeout(500);
    await page.selectOption('#invoice-voucher-type', 'sales');
    await selectComboboxOption(page, 'invoice-ledger', ledgerName);
    const productInputId = (await page.locator('[id^="invoice-product-"]').first().getAttribute('id')) || 'invoice-product-1';
    await selectComboboxOption(page, productInputId, sku);
    await page.locator('[id^="invoice-quantity-"]').first().fill('10');
    await page.click('button:has-text("Create invoice")');
    await expectSuccess(page, 'invoice created');

    // Get the invoice number from the first row
    const invoiceRow = page.locator('.invoice-row').first();
    const invoiceNumber = await invoiceRow.locator('.invoice-row__invoice-id').first().textContent();

    return { invoiceNumber: invoiceNumber?.replace('Invoice ', '') || 'Unknown', ledgerName, sku, productName };
  }

  test('displays credit notes page', async ({ authedPage: page }) => {
    await page.click('[href="/credit-notes"]');
    await expect(page.locator('h2')).toContainText('Credit Note Entry');
    await expect(page.locator('.nav-panel__title')).toContainText('Issued Credit Notes');
  });

  test('shows credit notes in navigation menu', async ({ authedPage: page }) => {
    const creditNotesLink = page.locator('a[href="/credit-notes"]');
    await expect(creditNotesLink).toBeVisible();
    await expect(creditNotesLink).toContainText('Credit Notes');
  });

  test('creates a credit note from the credit notes page', async ({ authedPage: page }) => {
    const { invoiceNumber, ledgerName } = await seedInvoiceForCreditNote(page);

    // Navigate to credit notes page
    await page.click('[href="/credit-notes"]');
    await page.waitForTimeout(500);

    // Select invoice
    await selectComboboxOption(page, 'cn-invoice', invoiceNumber);
    await page.waitForTimeout(300);

    // Select a line item to credit
    const productSelectId = (await page.locator('[id^="cn-product-"]').first().getAttribute('id')) || 'cn-product-1';
    const options = await page.locator(`#${productSelectId} option`);
    const optionCount = await options.count();
    
    // Select the first available option (skip the "Select item..." placeholder)
    if (optionCount > 1) {
      await page.selectOption(`#${productSelectId}`, { index: 1 });
    }

    // Set return quantity (less than original)
    await page.locator('[id^="cn-qty-"]').first().fill('3');

    // Optionally add a reason
    await page.fill('#cn-reason', 'Customer returned items');

    // Submit credit note
    await page.click('button:has-text("Create Credit Note")');
    await expectSuccess(page, 'Credit note created successfully');

    // Verify credit note appears in the list
    const creditNoteList = page.locator('.invoice-row');
    await expect(creditNoteList.first()).toBeVisible();
  });

  test('cancels a credit note', async ({ authedPage: page }) => {
    const { invoiceNumber } = await seedInvoiceForCreditNote(page);

    // Navigate to credit notes page
    await page.click('[href="/credit-notes"]');
    await page.waitForTimeout(500);

    // Create a credit note
    await selectComboboxOption(page, 'cn-invoice', invoiceNumber);
    await page.waitForTimeout(300);

    const productSelectId = (await page.locator('[id^="cn-product-"]').first().getAttribute('id')) || 'cn-product-1';
    const options = await page.locator(`#${productSelectId} option`);
    const optionCount = await options.count();
    if (optionCount > 1) {
      await page.selectOption(`#${productSelectId}`, { index: 1 });
    }

    await page.locator('[id^="cn-qty-"]').first().fill('2');
    await page.click('button:has-text("Create Credit Note")');
    await expectSuccess(page, 'Credit note created successfully');

    // Cancel the credit note
    const cancelButton = page.locator('button[title="Cancel credit note"]').first();
    await cancelButton.click();

    // Confirm cancel in dialog
    await page.click('button:has-text("Cancel Credit Note")');
    await expectSuccess(page, 'Credit note cancelled successfully');

    // Verify credit note is now marked as cancelled
    const creditNoteRow = page.locator('.invoice-row').first();
    await expect(creditNoteRow.locator('text=Cancelled')).toBeVisible();
  });

  test('shows credit status badge on invoice after creating credit note', async ({ authedPage: page }) => {
    const { invoiceNumber, ledgerName } = await seedInvoiceForCreditNote(page);

    // Create a credit note
    await page.click('[href="/credit-notes"]');
    await page.waitForTimeout(500);
    await selectComboboxOption(page, 'cn-invoice', invoiceNumber);
    await page.waitForTimeout(300);

    const productSelectId = (await page.locator('[id^="cn-product-"]').first().getAttribute('id')) || 'cn-product-1';
    const options = await page.locator(`#${productSelectId} option`);
    const optionCount = await options.count();
    if (optionCount > 1) {
      await page.selectOption(`#${productSelectId}`, { index: 1 });
    }

    await page.locator('[id^="cn-qty-"]').first().fill('5');
    await page.click('button:has-text("Create Credit Note")');
    await expectSuccess(page, 'Credit note created successfully');

    // Go back to invoices and verify credit status badge
    await page.click('[href="/invoices"]');
    await page.waitForTimeout(500);

    // Search for the invoice
    await page.fill('#invoice-search', ledgerName);
    await page.waitForTimeout(300);

    const invoiceRow = page.locator('.invoice-row').first();
    await expect(invoiceRow).toBeVisible();

    // Depending on quantity, could be "Partially Credited"
    const creditStatusBadge = invoiceRow.locator('.invoice-meta-chip', { hasText: /Credit|Credited/ }).first();
    await expect(creditStatusBadge).toBeVisible();
  });

  test('navigates to credit notes page from invoice "Create Credit Note" button', async ({ authedPage: page }) => {
    const { invoiceNumber, ledgerName } = await seedInvoiceForCreditNote(page);

    // Go to invoices page
    await page.click('[href="/invoices"]');
    await page.waitForTimeout(500);

    // Search for the invoice
    await page.fill('#invoice-search', ledgerName);
    await page.waitForTimeout(300);

    // Click the "Create Credit Note" button (Plus icon)
    const invoiceRow = page.locator('.invoice-row').first();
    const createCreditNoteButton = invoiceRow.locator('button[title="Create credit note"]');
    await expect(createCreditNoteButton).toBeVisible();
    await createCreditNoteButton.click();

    // Should navigate to credit notes page with the invoice pre-selected
    await page.waitForURL('**/credit-notes**');
    await expect(page.locator('h2')).toContainText('Credit Note Entry');

    // Verify the invoice is pre-selected in the form
    const invoiceSelect = page.locator('#cn-invoice');
    const selectedValue = await invoiceSelect.inputValue();
    await expect(selectedValue).not.toBe(''); // Should have a value, not empty
  });

  test('displays credit note summary with GST breakdown', async ({ authedPage: page }) => {
    const { invoiceNumber } = await seedInvoiceForCreditNote(page);

    // Navigate to credit notes page
    await page.click('[href="/credit-notes"]');
    await page.waitForTimeout(500);

    // Select invoice
    await selectComboboxOption(page, 'cn-invoice', invoiceNumber);
    await page.waitForTimeout(300);

    // Select a line item
    const productSelectId = (await page.locator('[id^="cn-product-"]').first().getAttribute('id')) || 'cn-product-1';
    const options = await page.locator(`#${productSelectId} option`);
    const optionCount = await options.count();
    if (optionCount > 1) {
      await page.selectOption(`#${productSelectId}`, { index: 1 });
    }

    // Set quantity
    await page.locator('[id^="cn-qty-"]').first().fill('2');

    // Verify summary box appears with calculated amounts
    const summaryBox = page.locator('.summary-box').last();
    await expect(summaryBox).toContainText('Credit summary');
    await expect(summaryBox).toContainText('Taxable');
    await expect(summaryBox).toContainText('Tax');
    await expect(summaryBox).toContainText('CGST');
    await expect(summaryBox).toContainText('SGST');
  });

  test('validates invoice selection is required', async ({ authedPage: page }) => {
    await page.click('[href="/credit-notes"]');
    await page.waitForTimeout(500);

    // Try to submit without selecting an invoice
    const submitButton = page.locator('button:has-text("Create Credit Note")');
    await expect(submitButton).toBeDisabled();
  });

  test('paginates credit notes list', async ({ authedPage: page }) => {
    const { invoiceNumber: invoiceNumber1 } = await seedInvoiceForCreditNote(page);
    const { invoiceNumber: invoiceNumber2 } = await seedInvoiceForCreditNote(page);
    const { invoiceNumber: invoiceNumber3 } = await seedInvoiceForCreditNote(page);

    // Create credit notes for all three invoices
    await page.click('[href="/credit-notes"]');
    await page.waitForTimeout(500);

    for (const invoiceNumber of [invoiceNumber1, invoiceNumber2, invoiceNumber3]) {
      await selectComboboxOption(page, 'cn-invoice', invoiceNumber);
      await page.waitForTimeout(300);

      const productSelectId = (await page.locator('[id^="cn-product-"]').first().getAttribute('id')) || 'cn-product-1';
      const options = await page.locator(`#${productSelectId} option`);
      const optionCount = await options.count();
      if (optionCount > 1) {
        await page.selectOption(`#${productSelectId}`, { index: 1 });
      }

      await page.locator('[id^="cn-qty-"]').first().fill('1');
      await page.click('button:has-text("Create Credit Note")');
      await expectSuccess(page, 'Credit note created successfully');

      // Clear form for next iteration
      await page.click('button:has-text("Clear")');
      await page.waitForTimeout(300);
    }

    // Verify pagination controls exist
    const paginationControls = page.locator('.button-row', { has: page.locator('button:has-text("Previous")') });
    await expect(paginationControls).toBeVisible();
  });

  test('searches credit notes by number', async ({ authedPage: page }) => {
    const { invoiceNumber: invoiceNumber1 } = await seedInvoiceForCreditNote(page);
    const { invoiceNumber: invoiceNumber2 } = await seedInvoiceForCreditNote(page);

    // Create credit notes
    await page.click('[href="/credit-notes"]');
    await page.waitForTimeout(500);

    for (const invoiceNumber of [invoiceNumber1, invoiceNumber2]) {
      await selectComboboxOption(page, 'cn-invoice', invoiceNumber);
      await page.waitForTimeout(300);

      const productSelectId = (await page.locator('[id^="cn-product-"]').first().getAttribute('id')) || 'cn-product-1';
      const options = await page.locator(`#${productSelectId} option`);
      const optionCount = await options.count();
      if (optionCount > 1) {
        await page.selectOption(`#${productSelectId}`, { index: 1 });
      }

      await page.locator('[id^="cn-qty-"]').first().fill('1');
      await page.click('button:has-text("Create Credit Note")');
      await expectSuccess(page, 'Credit note created successfully');
      await page.click('button:has-text("Clear")');
      await page.waitForTimeout(300);
    }

    // Search for one of the invoices
    await page.fill('#cn-search', invoiceNumber1);
    await page.waitForTimeout(300);

    // Should show credit note for invoiceNumber1
    const creditNoteRows = page.locator('.invoice-row');
    await expect(creditNoteRows.first()).toBeVisible();
  });
});
