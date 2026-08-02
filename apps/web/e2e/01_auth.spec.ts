import { test, expect } from '@playwright/test';

test.describe('Authentication Workflow', () => {
  test('should display sign-in page heading and role sign-in buttons', async ({ page }) => {
    await page.goto('/sign-in');
    
    // Verify main heading and brand logo text
    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
    await expect(page.getByText('PolicyLens AI')).toBeVisible();

    // Verify development role buttons exist
    await expect(page.getByRole('button', { name: 'Owner' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Admin' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Member' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Viewer' })).toBeVisible();
  });

  test('should handle dev authentication sign-in click', async ({ page }) => {
    await page.goto('/sign-in');
    
    // Click development Admin button to authenticate
    await page.getByRole('button', { name: 'Admin' }).click();
    
    // Verify redirect to workspace dashboard home
    await page.waitForURL('**/', { timeout: 5000 });
  });

  test('should redirect unauthenticated navigation to sign-in', async ({ page }) => {
    // Unauthenticated navigation to protected route /unauthorized
    await page.goto('/unauthorized');
    
    // Middleware intercepts and redirects to /sign-in?next=/unauthorized
    await page.waitForURL('**/sign-in?next=%2Funauthorized', { timeout: 5000 });
    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  });

  test('should display access denied on unauthorized page when authenticated', async ({ page }) => {
    // 1. Authenticate via dev button
    await page.goto('/sign-in');
    await page.getByRole('button', { name: 'Admin' }).click();
    await page.waitForURL('**/', { timeout: 5000 });

    // 2. Navigate to /unauthorized as authenticated user
    await page.goto('/unauthorized');
    await expect(page.getByText('Access denied')).toBeVisible();
    await expect(page.getByRole('heading', { name: 'You cannot open this workspace resource' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Return to PolicyLens' })).toBeVisible();
  });
});
