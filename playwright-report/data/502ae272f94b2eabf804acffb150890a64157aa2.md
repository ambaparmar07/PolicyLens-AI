# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: rag\document_ingestion.spec.ts >> E2E RAG Pipeline - Document Ingestion Lifecycle >> should upload policy document and complete 7-stage processing to searchable state
- Location: e2e\rag\document_ingestion.spec.ts:9:7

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
  4  | test.describe('E2E RAG Pipeline - Document Ingestion Lifecycle', () => {
  5  |   test.beforeEach(async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |   });
  8  | 
  9  |   test('should upload policy document and complete 7-stage processing to searchable state', async ({ page }) => {
  10 |     // 1. Ensure active workspace selection is loaded and synchronized
  11 |     const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
> 12 |     await expect(workspaceSelect).toBeVisible();
     |                                   ^ Error: expect(locator).toBeVisible() failed
  13 |     
  14 |     // Poll until a non-empty workspace ID is selected
  15 |     await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
  16 |     
  17 |     // Re-select active workspace to trigger state synchronization in DocumentManager
  18 |     const selectedVal = await workspaceSelect.inputValue();
  19 |     await workspaceSelect.selectOption(selectedVal);
  20 |     await page.waitForTimeout(1000);
  21 | 
  22 |     // 2. Prepare unique test document content & filename to prevent duplicate checksum rejection
  23 |     const executionId = Date.now();
  24 |     const documentName = `security_compliance_policy_${executionId}.txt`;
  25 |     const documentContent = `Security Compliance Policy
  26 | Execution ID: ${executionId}
  27 | 
  28 | Compliance audit logs must be retained for 7 years.
  29 | All security breaches must be reported to the CISO within 24 hours.`;
  30 | 
  31 |     // 3. Set file on dropzone input
  32 |     const fileInput = page.locator('input[type="file"]');
  33 |     await fileInput.setInputFiles({
  34 |       name: documentName,
  35 |       mimeType: 'text/plain',
  36 |       buffer: Buffer.from(documentContent, 'utf-8'),
  37 |     });
  38 | 
  39 |     // 4. Verify upload notification status text
  40 |     await expect(page.getByRole('status')).toContainText(/processed successfully|uploaded successfully|Processing queued/i, { timeout: 10000 });
  41 | 
  42 |     // 5. Verify document title appears in the workspace document list
  43 |     const documentTitleElement = page.getByText(documentName);
  44 |     await expect(documentTitleElement).toBeVisible({ timeout: 10000 });
  45 | 
  46 |     // 6. Verify processing/search index status reaches Searchable / Ready state
  47 |     await expect(page.getByText(/Searchable|Ready/i).first()).toBeVisible({ timeout: 20000 });
  48 |   });
  49 | });
  50 | 
```