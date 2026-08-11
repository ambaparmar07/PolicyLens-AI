# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: negative\error_handling.spec.ts >> E2E Negative & Error Handling Suite >> should keep Ask button disabled when question is empty
- Location: e2e\negative\error_handling.spec.ts:17:7

# Error details

```
Error: expect(locator).toBeDisabled() failed

Locator: getByRole('button', { name: 'Ask' })
Expected: disabled
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeDisabled" with timeout 5000ms
  - waiting for getByRole('button', { name: 'Ask' })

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
  4  | test.describe('E2E Negative & Error Handling Suite', () => {
  5  |   test('should reject unsupported file extension (.exe)', async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |     const fileInput = page.locator('input[type="file"]');
  8  |     await fileInput.setInputFiles({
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
> 20 |     await expect(askButton).toBeDisabled();
     |                             ^ Error: expect(locator).toBeDisabled() failed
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