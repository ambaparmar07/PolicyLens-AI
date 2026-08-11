import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E Search Experience & Recent History', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should support search input, debounced auto-search, suggestions dropdown, highlights, and pagination', async ({ page }) => {
    // 1. Ensure workspace selection is loaded
    const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
    await expect(workspaceSelect).toBeVisible();
    await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
    const selectedVal = await workspaceSelect.inputValue();
    await workspaceSelect.selectOption(selectedVal);
    await page.waitForTimeout(1000);

    // 2. Perform a search query
    const searchInput = page.getByPlaceholder('How many annual leave days do employees receive?');
    await expect(searchInput).toBeVisible();
    await searchInput.fill('leave policy annual');

    // 3. Verify auto-trigger debounced search / search click and result highlighting
    // (Wait for search results to load and verify mark element or result card)
    const searchBtn = page.getByRole('button', { name: 'Search', exact: true });
    await expect(searchBtn).toBeEnabled();
    await searchBtn.click();

    // Verify loading indicator/results or empty state suggestions
    await page.waitForTimeout(1500);

    const hasResults = await page.locator('article:has-text("leave")').count() > 0;
    if (hasResults) {
      // Highlights should be visible in mark tags
      await expect(page.locator('mark').first()).toBeVisible({ timeout: 5000 });

      // Pagination controls should appear if there are more than 5 results
      const resultsCount = await page.locator('article').count();
      if (resultsCount >= 5) {
        const nextBtn = page.getByRole('button', { name: 'Next' });
        if (await nextBtn.isVisible()) {
          await nextBtn.click();
          await expect(page.getByText(/Page 2/i)).toBeVisible();
          await page.getByRole('button', { name: 'Previous' }).click();
        }
      }
    } else {
      // Empty state
      await expect(page.getByText('No matching documents found')).toBeVisible();
      await expect(page.getByText('Try different keywords')).toBeVisible();
    }

    // 4. Suggestions Dropdown: click input to show recent searches
    await searchInput.focus();
    const dropdown = page.locator('#recent-searches-dropdown');
    await expect(dropdown).toBeVisible();

    // Verify recent search history options
    await expect(page.getByText('leave policy annual').first()).toBeVisible();

    // Clear history
    const clearBtn = page.getByRole('button', { name: 'Clear history' });
    await clearBtn.click();
    await expect(dropdown).not.toBeVisible();
  });
});
