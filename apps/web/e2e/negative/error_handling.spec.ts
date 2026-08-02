import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E Negative & Error Handling Suite', () => {
  test('should reject unsupported file extension (.exe)', async ({ page }) => {
    await loginAsRole(page, 'Admin');
    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: 'unsupported_script.exe',
      mimeType: 'application/x-msdownload',
      buffer: Buffer.from('Binary executable payload'),
    });

    await expect(page.getByRole('status')).toContainText(/Only PDF, Markdown, and plain-text files are supported/i, { timeout: 5000 });
  });

  test('should keep Ask button disabled when question is empty', async ({ page }) => {
    await loginAsRole(page, 'Admin');
    const askButton = page.getByRole('button', { name: 'Ask' });
    await expect(askButton).toBeDisabled();
  });

  test('should redirect unauthenticated request to unauthorized page', async ({ page }) => {
    await page.goto('/unauthorized');
    await page.waitForURL('**/sign-in?next=%2Funauthorized', { timeout: 5000 });
    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  });
});
