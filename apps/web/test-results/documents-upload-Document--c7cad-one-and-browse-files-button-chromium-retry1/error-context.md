# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: documents\upload.spec.ts >> Document Ingestion & Management >> should render document upload dropzone and browse files button
- Location: e2e\documents\upload.spec.ts:9:7

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByText('Drag and drop a policy document here')
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 5000ms
  - waiting for getByText('Drag and drop a policy document here')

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
  4  | test.describe('Document Ingestion & Management', () => {
  5  |   test.beforeEach(async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |   });
  8  | 
  9  |   test('should render document upload dropzone and browse files button', async ({ page }) => {
> 10 |     await expect(page.getByText('Drag and drop a policy document here')).toBeVisible();
     |                                                                          ^ Error: expect(locator).toBeVisible() failed
  11 |     await expect(page.getByRole('button', { name: 'Browse files' })).toBeVisible();
  12 |   });
  13 | 
  14 |   test('should reject invalid file extensions with error message', async ({ page }) => {
  15 |     const filePayload = {
  16 |       name: 'unsupported_binary.exe',
  17 |       mimeType: 'application/x-msdownload',
  18 |       buffer: Buffer.from('Binary executable payload'),
  19 |     };
  20 |     
  21 |     const fileInput = page.locator('input[type="file"]');
  22 |     if (await fileInput.count() > 0) {
  23 |       await fileInput.setInputFiles(filePayload);
  24 |       await expect(page.getByText(/Only .pdf, .md, .markdown, .txt|unsupported/i)).toBeVisible({ timeout: 5000 });
  25 |     }
  26 |   });
  27 | });
  28 | 
```