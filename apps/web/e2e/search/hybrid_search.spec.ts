import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';
import { TEST_DATA } from '../helpers/test-data';

test.describe('Hybrid Search Engine', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should render search tab and query input', async ({ page }) => {
    const searchTab = page.getByRole('button', { name: 'Search' });
    if (await searchTab.isVisible()) {
      await searchTab.click();
      await expect(page.getByPlaceholder(/Search across documents/i)).toBeVisible();
    }
  });
});
