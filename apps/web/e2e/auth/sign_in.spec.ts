import { test, expect } from '@playwright/test';
import { SELECTORS } from '../helpers/selectors';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E Auth - Sign In & Navigation', () => {
  test('should display sign-in page elements', async ({ page }) => {
    await page.goto('/sign-in');
    await expect(page.getByRole('heading', { name: SELECTORS.auth.signInHeading })).toBeVisible();
    await expect(page.getByText(SELECTORS.auth.brandText)).toBeVisible();
    await expect(page.getByRole('button', { name: SELECTORS.auth.adminButton })).toBeVisible();
  });

  test('should successfully sign in as Admin', async ({ page }) => {
    await loginAsRole(page, 'Admin');
    await expect(page.getByText(SELECTORS.auth.brandText)).toBeVisible();
  });

  test('should redirect unauthenticated access to sign-in', async ({ page }) => {
    await page.goto('/unauthorized');
    await page.waitForURL('**/sign-in?next=%2Funauthorized', { timeout: 5000 });
    await expect(page.getByRole('heading', { name: SELECTORS.auth.signInHeading })).toBeVisible();
  });

  test('should show unauthorized page for authenticated session', async ({ page }) => {
    await loginAsRole(page, 'Admin');
    await page.goto('/unauthorized');
    await expect(page.getByText(SELECTORS.unauthorized.accessDeniedText)).toBeVisible();
    await expect(page.getByRole('heading', { name: SELECTORS.unauthorized.resourceHeading })).toBeVisible();
  });
});
