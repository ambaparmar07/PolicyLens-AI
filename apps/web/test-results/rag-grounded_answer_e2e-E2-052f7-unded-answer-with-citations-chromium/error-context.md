# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: rag\grounded_answer_e2e.spec.ts >> E2E RAG Pipeline - Grounded Answer & Citation Lifecycle >> should upload policy document, ask question, and receive grounded answer with citations
- Location: e2e\rag\grounded_answer_e2e.spec.ts:9:7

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
  4  | test.describe('E2E RAG Pipeline - Grounded Answer & Citation Lifecycle', () => {
  5  |   test.beforeEach(async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |   });
  8  | 
  9  |   test('should upload policy document, ask question, and receive grounded answer with citations', async ({ page }) => {
  10 |     // 1. Ensure active workspace selection is loaded and synchronized
  11 |     const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
> 12 |     await expect(workspaceSelect).toBeVisible();
     |                                   ^ Error: expect(locator).toBeVisible() failed
  13 |     await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
  14 |     const selectedVal = await workspaceSelect.inputValue();
  15 |     await workspaceSelect.selectOption(selectedVal);
  16 |     await page.waitForTimeout(1000);
  17 | 
  18 |     // 2. Prepare and upload unique test document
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
  34 |     // 3. Verify upload notification status text
  35 |     await expect(page.getByRole('status')).toContainText(/processed successfully|uploaded successfully|Processing queued/i, { timeout: 10000 });
  36 | 
  37 |     // 4. Verify search index status reaches Searchable / Ready state
  38 |     await expect(page.getByText(/Searchable|Ready/i).first()).toBeVisible({ timeout: 20000 });
  39 | 
  40 |     // 5. Uniquely locate the Ask Documents section via its heading ancestor
  41 |     const askHeading = page.getByRole('heading', { name: 'Ask documents' });
  42 |     await expect(askHeading).toBeVisible();
  43 |     const askSection = askHeading.locator('xpath=ancestor::section[1]');
  44 | 
  45 |     // 6. Enter factual question into question textarea
  46 |     const questionInput = askSection.getByPlaceholder('How many annual leave days are provided?');
  47 |     await expect(questionInput).toBeVisible();
  48 |     await questionInput.fill('What is the retention period for compliance logs?');
  49 | 
  50 |     // 7. Click Ask button to submit query
  51 |     const askButton = askSection.getByRole('button', { name: 'Ask' });
  52 |     await expect(askButton).toBeEnabled();
  53 |     await askButton.click();
  54 | 
  55 |     // 8. Locate generated answer container article inside Ask Documents section
  56 |     const answerArticle = askSection.locator('article');
  57 |     await expect(answerArticle).toBeVisible({ timeout: 20000 });
  58 | 
  59 |     // 9. Verify answer content contains valid retention period information (365 days / 7 years / seven / retained)
  60 |     await expect(answerArticle).toContainText(/365 days|7 years|seven|retained/i);
  61 | 
  62 |     // 10. Verify inline citation text [C1] is rendered inside Ask Documents section
  63 |     await expect(askSection.getByText('[C1]')).toBeVisible({ timeout: 10000 });
  64 |   });
  65 | });
  66 | 
```