# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: auth\sign_in.spec.ts >> E2E Auth - Sign In & Navigation >> should successfully sign in as Admin
- Location: e2e\auth\sign_in.spec.ts:13:7

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByText('PolicyLens AI')
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 5000ms
  - waiting for getByText('PolicyLens AI')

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
  2  | import { SELECTORS } from '../helpers/selectors';
  3  | import { loginAsRole } from '../helpers/auth';
  4  | 
  5  | test.describe('E2E Auth - Sign In & Navigation', () => {
  6  |   test('should display sign-in page elements', async ({ page }) => {
  7  |     await page.goto('/sign-in');
  8  |     await expect(page.getByRole('heading', { name: SELECTORS.auth.signInHeading })).toBeVisible();
  9  |     await expect(page.getByText(SELECTORS.auth.brandText)).toBeVisible();
  10 |     await expect(page.getByRole('button', { name: SELECTORS.auth.adminButton })).toBeVisible();
  11 |   });
  12 | 
  13 |   test('should successfully sign in as Admin', async ({ page }) => {
  14 |     await loginAsRole(page, 'Admin');
> 15 |     await expect(page.getByText(SELECTORS.auth.brandText)).toBeVisible();
     |                                                            ^ Error: expect(locator).toBeVisible() failed
  16 |   });
  17 | 
  18 |   test('should redirect unauthenticated access to sign-in', async ({ page }) => {
  19 |     await page.goto('/unauthorized');
  20 |     await page.waitForURL('**/sign-in?next=%2Funauthorized', { timeout: 5000 });
  21 |     await expect(page.getByRole('heading', { name: SELECTORS.auth.signInHeading })).toBeVisible();
  22 |   });
  23 | 
  24 |   test('should show unauthorized page for authenticated session', async ({ page }) => {
  25 |     await loginAsRole(page, 'Admin');
  26 |     await page.goto('/unauthorized');
  27 |     await expect(page.getByText(SELECTORS.unauthorized.accessDeniedText)).toBeVisible();
  28 |     await expect(page.getByRole('heading', { name: SELECTORS.unauthorized.resourceHeading })).toBeVisible();
  29 |   });
  30 | });
  31 | 
```