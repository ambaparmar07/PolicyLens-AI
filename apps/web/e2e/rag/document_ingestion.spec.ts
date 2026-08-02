import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E RAG Pipeline - Document Ingestion Lifecycle', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should upload policy document and complete 7-stage processing to searchable state', async ({ page }) => {
    // 1. Ensure active workspace selection is loaded and synchronized
    const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
    await expect(workspaceSelect).toBeVisible();
    
    // Poll until a non-empty workspace ID is selected
    await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
    
    // Re-select active workspace to trigger state synchronization in DocumentManager
    const selectedVal = await workspaceSelect.inputValue();
    await workspaceSelect.selectOption(selectedVal);
    await page.waitForTimeout(1000);

    // 2. Prepare unique test document content & filename to prevent duplicate checksum rejection
    const executionId = Date.now();
    const documentName = `security_compliance_policy_${executionId}.txt`;
    const documentContent = `Security Compliance Policy
Execution ID: ${executionId}

Compliance audit logs must be retained for 7 years.
All security breaches must be reported to the CISO within 24 hours.`;

    // 3. Set file on dropzone input
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: documentName,
      mimeType: 'text/plain',
      buffer: Buffer.from(documentContent, 'utf-8'),
    });

    // 4. Verify upload notification status text
    await expect(page.getByRole('status')).toContainText(/processed successfully|uploaded successfully|Processing queued/i, { timeout: 10000 });

    // 5. Verify document title appears in the workspace document list
    const documentTitleElement = page.getByText(documentName);
    await expect(documentTitleElement).toBeVisible({ timeout: 10000 });

    // 6. Verify processing/search index status reaches Searchable / Ready state
    await expect(page.getByText(/Searchable|Ready/i).first()).toBeVisible({ timeout: 20000 });
  });
});
