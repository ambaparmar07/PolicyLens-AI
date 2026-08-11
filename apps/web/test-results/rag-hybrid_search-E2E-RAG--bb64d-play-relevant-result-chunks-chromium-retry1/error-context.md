# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: rag\hybrid_search.spec.ts >> E2E RAG Pipeline - Hybrid Search Engine >> should upload policy document, search query, and display relevant result chunks
- Location: e2e\rag\hybrid_search.spec.ts:9:7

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
  4  | test.describe('E2E RAG Pipeline - Hybrid Search Engine', () => {
  5  |   test.beforeEach(async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |   });
  8  | 
  9  |   test('should upload policy document, search query, and display relevant result chunks', async ({ page }) => {
  10 |     // 1. Ensure active workspace selection is loaded and synchronized
  11 |     const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
> 12 |     await expect(workspaceSelect).toBeVisible();
     |                                   ^ Error: expect(locator).toBeVisible() failed
  13 |     await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
  14 |     const selectedVal = await workspaceSelect.inputValue();
  15 |     await workspaceSelect.selectOption(selectedVal);
  16 |     await page.waitForTimeout(1000);
  17 | 
  18 |     // 2. Upload unique test policy document
  19 |     const executionId = Date.now();
  20 |     const documentName = `security_compliance_policy_${executionId}.txt`;
  21 |     const documentContent = `Security Compliance Policy
  22 | Execution ID: ${executionId}
  23 | 
  24 | Compliance audit logs must be retained for 7 years.
  25 | All security breaches must be reported to the CISO within 24 hours.`;
  26 | 
  27 |     const fileInput = page.locator('input[type="file"]');
  28 |     await fileInput.setInputFiles({
  29 |       name: documentName,
  30 |       mimeType: 'text/plain',
  31 |       buffer: Buffer.from(documentContent, 'utf-8'),
  32 |     });
  33 | 
  34 |     // 3. Verify upload notification and searchable index status
  35 |     await expect(page.getByRole('status')).toContainText(/processed successfully|uploaded successfully|Processing queued/i, { timeout: 10000 });
  36 |     await expect(page.getByText(/Searchable|Ready/i).first()).toBeVisible({ timeout: 20000 });
  37 | 
  38 |     // 4. Uniquely locate Policy Retrieval section via its heading
  39 |     const retrievalHeading = page.getByRole('heading', { name: 'Policy retrieval' });
  40 |     await expect(retrievalHeading).toBeVisible();
  41 |     const retrievalSection = retrievalHeading.locator('xpath=ancestor::section[1]');
  42 | 
  43 |     // 5. Fill search query input inside Policy Retrieval section
  44 |     const searchInput = retrievalSection.getByPlaceholder('How many annual leave days do employees receive?');
  45 |     await expect(searchInput).toBeVisible();
  46 |     await searchInput.fill('compliance logs');
  47 | 
  48 |     // 6. Click Search button inside Policy Retrieval section using exact matching
  49 |     const searchButton = retrievalSection.getByRole('button', { name: 'Search', exact: true });
  50 |     await expect(searchButton).toBeEnabled();
  51 |     await searchButton.click();
  52 | 
  53 |     // 7. Verify search result chunk is displayed with document title and compliance snippet
  54 |     await expect(page.getByText(documentName).first()).toBeVisible({ timeout: 15000 });
  55 |     await expect(page.getByText(/compliance|security|logs/i).first()).toBeVisible({ timeout: 15000 });
  56 |   });
  57 | });
  58 | 
```