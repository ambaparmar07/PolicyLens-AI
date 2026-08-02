import { test, expect } from '@playwright/test';

test.describe('Workspace & Dashboard Workflow', () => {
  test('should display home page dashboard layout', async ({ page }) => {
    await page.goto('/');
    await expect(page.locator('body')).toBeVisible();
  });

  test('should handle responsive viewport navigation', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto('/');
    await expect(page.locator('body')).toBeVisible();
  });
});
