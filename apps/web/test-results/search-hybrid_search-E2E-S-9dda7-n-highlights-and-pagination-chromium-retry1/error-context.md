# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: search\hybrid_search.spec.ts >> E2E Search Experience & Recent History >> should support search input, debounced auto-search, suggestions dropdown, highlights, and pagination
- Location: e2e\search\hybrid_search.spec.ts:9:7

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
  4  | test.describe('E2E Search Experience & Recent History', () => {
  5  |   test.beforeEach(async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |   });
  8  | 
  9  |   test('should support search input, debounced auto-search, suggestions dropdown, highlights, and pagination', async ({ page }) => {
  10 |     // 1. Ensure workspace selection is loaded
  11 |     const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
> 12 |     await expect(workspaceSelect).toBeVisible();
     |                                   ^ Error: expect(locator).toBeVisible() failed
  13 |     await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
  14 |     const selectedVal = await workspaceSelect.inputValue();
  15 |     await workspaceSelect.selectOption(selectedVal);
  16 |     await page.waitForTimeout(1000);
  17 | 
  18 |     // 2. Perform a search query
  19 |     const searchInput = page.getByPlaceholder('How many annual leave days do employees receive?');
  20 |     await expect(searchInput).toBeVisible();
  21 |     await searchInput.fill('leave policy annual');
  22 | 
  23 |     // 3. Verify auto-trigger debounced search / search click and result highlighting
  24 |     // (Wait for search results to load and verify mark element or result card)
  25 |     const searchBtn = page.getByRole('button', { name: 'Search', exact: true });
  26 |     await expect(searchBtn).toBeEnabled();
  27 |     await searchBtn.click();
  28 | 
  29 |     // Verify loading indicator/results or empty state suggestions
  30 |     await page.waitForTimeout(1500);
  31 | 
  32 |     const hasResults = await page.locator('article:has-text("leave")').count() > 0;
  33 |     if (hasResults) {
  34 |       // Highlights should be visible in mark tags
  35 |       await expect(page.locator('mark').first()).toBeVisible({ timeout: 5000 });
  36 | 
  37 |       // Pagination controls should appear if there are more than 5 results
  38 |       const resultsCount = await page.locator('article').count();
  39 |       if (resultsCount >= 5) {
  40 |         const nextBtn = page.getByRole('button', { name: 'Next' });
  41 |         if (await nextBtn.isVisible()) {
  42 |           await nextBtn.click();
  43 |           await expect(page.getByText(/Page 2/i)).toBeVisible();
  44 |           await page.getByRole('button', { name: 'Previous' }).click();
  45 |         }
  46 |       }
  47 |     } else {
  48 |       // Empty state
  49 |       await expect(page.getByText('No matching documents found')).toBeVisible();
  50 |       await expect(page.getByText('Try different keywords')).toBeVisible();
  51 |     }
  52 | 
  53 |     // 4. Suggestions Dropdown: click input to show recent searches
  54 |     await searchInput.focus();
  55 |     const dropdown = page.locator('#recent-searches-dropdown');
  56 |     await expect(dropdown).toBeVisible();
  57 | 
  58 |     // Verify recent search history options
  59 |     await expect(page.getByText('leave policy annual').first()).toBeVisible();
  60 | 
  61 |     // Clear history
  62 |     const clearBtn = page.getByRole('button', { name: 'Clear history' });
  63 |     await clearBtn.click();
  64 |     await expect(dropdown).not.toBeVisible();
  65 |   });
  66 | });
  67 | 
```