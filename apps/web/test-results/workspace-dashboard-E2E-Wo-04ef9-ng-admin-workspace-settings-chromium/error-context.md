# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: workspace\dashboard.spec.ts >> E2E Workspace - Dashboard & Navigation >> should render main workspace shell layout, overview metrics cards, analytics charts, and support saving admin workspace settings
- Location: e2e\workspace\dashboard.spec.ts:9:7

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
  2  | import { loginAsRole } from '../helpers/auth';
  3  | 
  4  | test.describe('E2E Workspace - Dashboard & Navigation', () => {
  5  |   test.beforeEach(async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |   });
  8  | 
  9  |   test('should render main workspace shell layout, overview metrics cards, analytics charts, and support saving admin workspace settings', async ({ page }) => {
  10 |     await expect(page.locator('body')).toBeVisible();
> 11 |     await expect(page.getByText('PolicyLens AI')).toBeVisible();
     |                                                   ^ Error: expect(locator).toBeVisible() failed
  12 | 
  13 |     // 1. Check workspace selection and wait for loading
  14 |     const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
  15 |     await expect(workspaceSelect).toBeVisible();
  16 |     await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
  17 |     
  18 |     const selectedVal = await workspaceSelect.inputValue();
  19 |     await workspaceSelect.selectOption(selectedVal);
  20 |     await page.waitForTimeout(1000);
  21 | 
  22 |     // 2. Verify Analytics Dashboard overview cards render correctly
  23 |     await expect(page.getByText('Admin & usage analytics')).toBeVisible();
  24 |     await expect(page.getByText('WORKSPACE METRICS')).toBeVisible();
  25 |     
  26 |     // Total documents, indexing status, total searches, average latency overview cards
  27 |     await expect(page.getByText('Documents', { exact: true })).toBeVisible();
  28 |     await expect(page.getByText('Indexing status')).toBeVisible();
  29 |     await expect(page.getByText('Total searches')).toBeVisible();
  30 |     await expect(page.getByText('Avg latency')).toBeVisible();
  31 | 
  32 |     // 3. Verify charts render correctly
  33 |     await expect(page.getByText('Document status breakdown')).toBeVisible();
  34 |     await expect(page.getByText('Model performance distribution')).toBeVisible();
  35 | 
  36 |     // 4. Verify Export logs buttons exist and are active
  37 |     const exportCsvBtn = page.getByRole('button', { name: /Export CSV/i });
  38 |     const exportJsonBtn = page.getByRole('button', { name: /Export JSON/i });
  39 |     await expect(exportCsvBtn).toBeVisible();
  40 |     await expect(exportJsonBtn).toBeVisible();
  41 | 
  42 |     // 5. Verify Workspace settings form inputs exist
  43 |     const workspaceNameInput = page.locator('label:has-text("Workspace Name") + input');
  44 |     await expect(workspaceNameInput).toBeVisible();
  45 |     
  46 |     const initialName = await workspaceNameInput.inputValue();
  47 |     await workspaceNameInput.fill(`${initialName} (Updated)`);
  48 | 
  49 |     // Verify default options selections
  50 |     const searchModeSelect = page.locator('label:has-text("Default Search Mode") + select');
  51 |     await expect(searchModeSelect).toBeVisible();
  52 |     await searchModeSelect.selectOption('hybrid_reranked');
  53 | 
  54 |     const aiModelSelect = page.locator('label:has-text("Default AI Model") + select');
  55 |     await expect(aiModelSelect).toBeVisible();
  56 |     await aiModelSelect.selectOption('gpt-4o');
  57 | 
  58 |     // Save Settings
  59 |     const saveSettingsBtn = page.getByRole('button', { name: /Save settings/i });
  60 |     await expect(saveSettingsBtn).toBeVisible();
  61 |     await saveSettingsBtn.click();
  62 | 
  63 |     // Verify success status indicator
  64 |     await page.waitForTimeout(500);
  65 |     const statusText = page.locator('form').getByText(/Settings saved|success/i);
  66 |     if (await statusText.isVisible()) {
  67 |       await expect(statusText).toBeVisible();
  68 |     }
  69 |   });
  70 | });
  71 | 
```