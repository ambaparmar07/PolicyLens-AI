# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: negative\error_handling.spec.ts >> E2E Negative & Error Handling Suite >> should reject unsupported file extension (.exe)
- Location: e2e\negative\error_handling.spec.ts:5:7

# Error details

```
Test timeout of 30000ms exceeded.
```

```
Error: locator.setInputFiles: Test timeout of 30000ms exceeded.
Call log:
  - waiting for locator('input[type="file"]')

```

# Page snapshot

```yaml
- generic [active] [ref=f1e1]:
  - main [ref=f1e2]:
    - generic [ref=f1e3]:
      - paragraph [ref=f1e4]: Failed to fetch
      - link "Return to sign in" [ref=f1e5] [cursor=pointer]:
        - /url: /sign-in
  - button "Open Next.js Dev Tools" [ref=f1e11] [cursor=pointer]
  - alert [ref=f1e15]
```

# Test source

```ts
  1  | import { test, expect } from '@playwright/test';
  2  | import { loginAsRole } from '../helpers/auth';
  3  | 
  4  | test.describe('E2E Negative & Error Handling Suite', () => {
  5  |   test('should reject unsupported file extension (.exe)', async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |     const fileInput = page.locator('input[type="file"]');
> 8  |     await fileInput.setInputFiles({
     |     ^ Error: locator.setInputFiles: Test timeout of 30000ms exceeded.
  9  |       name: 'unsupported_script.exe',
  10 |       mimeType: 'application/x-msdownload',
  11 |       buffer: Buffer.from('Binary executable payload'),
  12 |     });
  13 | 
  14 |     await expect(page.getByRole('status')).toContainText(/Only PDF, Markdown, and plain-text files are supported/i, { timeout: 5000 });
  15 |   });
  16 | 
  17 |   test('should keep Ask button disabled when question is empty', async ({ page }) => {
  18 |     await loginAsRole(page, 'Admin');
  19 |     const askButton = page.getByRole('button', { name: 'Ask' });
  20 |     await expect(askButton).toBeDisabled();
  21 |   });
  22 | 
  23 |   test('should redirect unauthenticated request to unauthorized page', async ({ page }) => {
  24 |     await page.goto('/unauthorized');
  25 |     await page.waitForURL('**/sign-in?next=%2Funauthorized', { timeout: 5000 });
  26 |     await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  27 |   });
  28 | });
  29 | 
```