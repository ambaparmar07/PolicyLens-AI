import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E Document Management Lifecycle', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should upload document, expand chunk details, and view chunk content', async ({ page }) => {
    // 1. Ensure active workspace selection is loaded and synchronized
    const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
    await expect(workspaceSelect).toBeVisible();
    await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
    const selectedVal = await workspaceSelect.inputValue();
    await workspaceSelect.selectOption(selectedVal);
    await page.waitForTimeout(1000);

    // 2. Upload document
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

    // 3. Verify upload notification and document row presence
    await expect(page.getByRole('status')).toContainText(/processed successfully|uploaded successfully|Processing queued/i, { timeout: 10000 });
    const documentTitle = page.getByText(documentName);
    await expect(documentTitle).toBeVisible({ timeout: 10000 });

    // 4. Click document card to expand chunk details
    await documentTitle.click();

    // 5. Verify chunk details load
    await expect(page.getByText(/Chunk 1/i).first()).toBeVisible({ timeout: 10000 });
  });
});
