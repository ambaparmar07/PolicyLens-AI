import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E RAG Pipeline - Hybrid Search Engine', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should upload policy document, search query, and display relevant result chunks', async ({ page }) => {
    // 1. Ensure active workspace selection is loaded and synchronized
    const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
    await expect(workspaceSelect).toBeVisible();
    await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
    const selectedVal = await workspaceSelect.inputValue();
    await workspaceSelect.selectOption(selectedVal);
    await page.waitForTimeout(1000);

    // 2. Upload unique test policy document
    const executionId = Date.now();
    const documentName = `security_compliance_policy_${executionId}.txt`;
    const documentContent = `Security Compliance Policy
Execution ID: ${executionId}

Compliance audit logs must be retained for 7 years.
All security breaches must be reported to the CISO within 24 hours.`;

    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: documentName,
      mimeType: 'text/plain',
      buffer: Buffer.from(documentContent, 'utf-8'),
    });

    // 3. Verify upload notification and searchable index status
    await expect(page.getByRole('status')).toContainText(/processed successfully|uploaded successfully|Processing queued/i, { timeout: 10000 });
    await expect(page.getByText(/Searchable|Ready/i).first()).toBeVisible({ timeout: 20000 });

    // 4. Uniquely locate Policy Retrieval section via its heading
    const retrievalHeading = page.getByRole('heading', { name: 'Policy retrieval' });
    await expect(retrievalHeading).toBeVisible();
    const retrievalSection = retrievalHeading.locator('xpath=ancestor::section[1]');

    // 5. Fill search query input inside Policy Retrieval section
    const searchInput = retrievalSection.getByPlaceholder('How many annual leave days do employees receive?');
    await expect(searchInput).toBeVisible();
    await searchInput.fill('compliance logs');

    // 6. Click Search button inside Policy Retrieval section using exact matching
    const searchButton = retrievalSection.getByRole('button', { name: 'Search', exact: true });
    await expect(searchButton).toBeEnabled();
    await searchButton.click();

    // 7. Verify search result chunk is displayed with document title and compliance snippet
    await expect(page.getByText(documentName).first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/compliance|security|logs/i).first()).toBeVisible({ timeout: 15000 });
  });
});
