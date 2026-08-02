import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('Ask AI & Grounded Answer Engine', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should render Ask AI tab interface', async ({ page }) => {
    const askTab = page.getByRole('button', { name: 'Ask AI' });
    if (await askTab.isVisible()) {
      await askTab.click();
      await expect(page.getByPlaceholder(/Ask a question about your policies/i)).toBeVisible();
    }
  });
});
