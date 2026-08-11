# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: documents\document_management.spec.ts >> E2E Document Management Lifecycle >> full document management lifecycle: upload, view metadata, rename, download, filter/sort, delete
- Location: e2e\documents\document_management.spec.ts:9:7

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByRole('combobox', { name: 'Active workspace' })
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 5000ms
  - waiting for getByRole('combobox', { name: 'Active workspace' })

```

```yaml
- main:
  - paragraph: Failed to fetch
  - link "Return to sign in":
    - /url: /sign-in
- alert
```

# Test source

```ts
  1  | import { test, expect } from '@playwright/test';
  2  | import { loginAsRole } from '../helpers/auth';
  3  | 
  4  | test.describe('E2E Document Management Lifecycle', () => {
  5  |   test.beforeEach(async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |   });
  8  | 
  9  |   test('full document management lifecycle: upload, view metadata, rename, download, filter/sort, delete', async ({ page }) => {
  10 |     // 1. Ensure active workspace selection is loaded
  11 |     const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
> 12 |     await expect(workspaceSelect).toBeVisible();
     |                                   ^ Error: expect(locator).toBeVisible() failed
  13 |     await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
  14 |     const selectedVal = await workspaceSelect.inputValue();
  15 |     await workspaceSelect.selectOption(selectedVal);
  16 |     await page.waitForTimeout(1000);
  17 | 
  18 |     // 2. Upload test document
  19 |     const executionId = Date.now();
  20 |     const documentName = `sec_policy_${executionId}.txt`;
  21 |     const documentContent = `Security Compliance Policy ${executionId}\nAll audit logs must be retained for 7 years.`;
  22 | 
  23 |     const fileInput = page.locator('input[type="file"]');
  24 |     await fileInput.setInputFiles({
  25 |       name: documentName,
  26 |       mimeType: 'text/plain',
  27 |       buffer: Buffer.from(documentContent, 'utf-8'),
  28 |     });
  29 | 
  30 |     // 3. Verify upload status notification and presence
  31 |     await expect(page.getByRole('status')).toContainText(/uploaded successfully|Processing queued/i, { timeout: 10000 });
  32 |     const documentTitle = page.getByText(documentName);
  33 |     await expect(documentTitle).toBeVisible({ timeout: 10000 });
  34 | 
  35 |     // 4. View Metadata modal
  36 |     const metadataBtn = page.getByRole('button', { name: 'View Metadata' }).first();
  37 |     await metadataBtn.click();
  38 |     await expect(page.getByText('Document metadata')).toBeVisible();
  39 |     await expect(page.getByText(documentName)).toBeVisible();
  40 |     await page.getByRole('button', { name: 'Close' }).click();
  41 | 
  42 |     // 5. Rename Document
  43 |     const renameBtn = page.getByRole('button', { name: 'Rename' }).first();
  44 |     await renameBtn.click();
  45 |     await expect(page.getByText('Rename document')).toBeVisible();
  46 |     const newTitle = `Renamed_Policy_${executionId}`;
  47 |     const renameInput = page.getByPlaceholder('Document title');
  48 |     await renameInput.fill(newTitle);
  49 |     await page.getByRole('button', { name: 'Save title' }).click();
  50 |     await expect(page.getByRole('status')).toContainText(/renamed to/i, { timeout: 10000 });
  51 |     await expect(page.getByText(newTitle)).toBeVisible();
  52 | 
  53 |     // 6. Search / Filter Documents
  54 |     const searchInput = page.getByPlaceholder('Filter by title or filename...');
  55 |     await searchInput.fill(newTitle);
  56 |     await expect(page.getByText(newTitle)).toBeVisible();
  57 | 
  58 |     // Clear filter
  59 |     await searchInput.fill('non_existent_policy_query_xyz');
  60 |     await expect(page.getByText('No policy documents found')).toBeVisible();
  61 |     await page.getByRole('button', { name: 'Reset filters' }).click();
  62 |     await expect(page.getByText(newTitle)).toBeVisible();
  63 | 
  64 |     // 7. Delete Document
  65 |     const deleteBtn = page.getByRole('button', { name: 'Delete' }).first();
  66 |     await deleteBtn.click();
  67 |     await expect(page.getByText('Delete document')).toBeVisible();
  68 |     await page.getByRole('button', { name: 'Confirm delete' }).click();
  69 |     await expect(page.getByRole('status')).toContainText(/deleted/i, { timeout: 10000 });
  70 |   });
  71 | });
  72 | 
```