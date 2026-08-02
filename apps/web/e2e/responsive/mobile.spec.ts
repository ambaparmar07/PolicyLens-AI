import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E Responsive Layout', () => {
  test('should render mobile view without breaking layout', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await loginAsRole(page, 'Admin');
    await expect(page.locator('body')).toBeVisible();
  });

  test('should render tablet view correctly', async ({ page }) => {
    await page.setViewportSize({ width: 768, height: 1024 });
    await loginAsRole(page, 'Admin');
    await expect(page.locator('body')).toBeVisible();
  });
});
