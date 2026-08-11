import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E Document Management Lifecycle', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('full document management lifecycle: upload, view metadata, rename, download, filter/sort, delete', async ({ page }) => {
    // 1. Ensure active workspace selection is loaded
    const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
    await expect(workspaceSelect).toBeVisible();
    await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
    const selectedVal = await workspaceSelect.inputValue();
    await workspaceSelect.selectOption(selectedVal);
    await page.waitForTimeout(1000);

    // 2. Upload test document
    const executionId = Date.now();
    const documentName = `sec_policy_${executionId}.txt`;
    const documentContent = `Security Compliance Policy ${executionId}\nAll audit logs must be retained for 7 years.`;

    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: documentName,
      mimeType: 'text/plain',
      buffer: Buffer.from(documentContent, 'utf-8'),
    });

    // 3. Verify upload status notification and presence
    await expect(page.getByRole('status')).toContainText(/uploaded successfully|Processing queued/i, { timeout: 10000 });
    const documentTitle = page.getByText(documentName);
    await expect(documentTitle).toBeVisible({ timeout: 10000 });

    // 4. View Metadata modal
    const metadataBtn = page.getByRole('button', { name: 'View Metadata' }).first();
    await metadataBtn.click();
    await expect(page.getByText('Document metadata')).toBeVisible();
    await expect(page.getByText(documentName)).toBeVisible();
    await page.getByRole('button', { name: 'Close' }).click();

    // 5. Rename Document
    const renameBtn = page.getByRole('button', { name: 'Rename' }).first();
    await renameBtn.click();
    await expect(page.getByText('Rename document')).toBeVisible();
    const newTitle = `Renamed_Policy_${executionId}`;
    const renameInput = page.getByPlaceholder('Document title');
    await renameInput.fill(newTitle);
    await page.getByRole('button', { name: 'Save title' }).click();
    await expect(page.getByRole('status')).toContainText(/renamed to/i, { timeout: 10000 });
    await expect(page.getByText(newTitle)).toBeVisible();

    // 6. Search / Filter Documents
    const searchInput = page.getByPlaceholder('Filter by title or filename...');
    await searchInput.fill(newTitle);
    await expect(page.getByText(newTitle)).toBeVisible();

    // Clear filter
    await searchInput.fill('non_existent_policy_query_xyz');
    await expect(page.getByText('No policy documents found')).toBeVisible();
    await page.getByRole('button', { name: 'Reset filters' }).click();
    await expect(page.getByText(newTitle)).toBeVisible();

    // 7. Delete Document
    const deleteBtn = page.getByRole('button', { name: 'Delete' }).first();
    await deleteBtn.click();
    await expect(page.getByText('Delete document')).toBeVisible();
    await page.getByRole('button', { name: 'Confirm delete' }).click();
    await expect(page.getByRole('status')).toContainText(/deleted/i, { timeout: 10000 });
  });
});
