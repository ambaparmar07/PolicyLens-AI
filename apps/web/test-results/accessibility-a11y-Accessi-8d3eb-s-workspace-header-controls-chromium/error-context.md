# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: accessibility\a11y.spec.ts >> Accessibility & Keyboard Navigation >> should support keyboard tabbing across workspace header controls
- Location: e2e\accessibility\a11y.spec.ts:5:7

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
  4  | test.describe('Accessibility & Keyboard Navigation', () => {
  5  |   test('should support keyboard tabbing across workspace header controls', async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |     
  8  |     // 1. Focus the workspace select dropdown
  9  |     const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
> 10 |     await expect(workspaceSelect).toBeVisible();
     |                                   ^ Error: expect(locator).toBeVisible() failed
  11 |     await workspaceSelect.focus();
  12 |     await expect(workspaceSelect).toBeFocused();
  13 | 
  14 |     // 2. Tab to the Create workspace button
  15 |     await page.keyboard.press('Tab');
  16 |     const createButton = page.getByRole('button', { name: 'Create workspace' });
  17 |     await expect(createButton).toBeFocused();
  18 | 
  19 |     // 3. Tab to the Sign out button
  20 |     await page.keyboard.press('Tab');
  21 |     const signOutButton = page.getByRole('button', { name: 'Sign out' });
  22 |     await expect(signOutButton).toBeFocused();
  23 |   });
  24 | });
  25 | 
```