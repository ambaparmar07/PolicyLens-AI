import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E Workspace - Dashboard & Navigation', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should render main workspace shell layout', async ({ page }) => {
    await expect(page.locator('body')).toBeVisible();
    await expect(page.getByText('PolicyLens AI')).toBeVisible();
  });
});
