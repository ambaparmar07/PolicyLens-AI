import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('Accessibility & Keyboard Navigation', () => {
  test('should support keyboard tabbing across workspace header controls', async ({ page }) => {
    await loginAsRole(page, 'Admin');
    
    // 1. Focus the workspace select dropdown
    const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
    await expect(workspaceSelect).toBeVisible();
    await workspaceSelect.focus();
    await expect(workspaceSelect).toBeFocused();

    // 2. Tab to the Create workspace button
    await page.keyboard.press('Tab');
    const createButton = page.getByRole('button', { name: 'Create workspace' });
    await expect(createButton).toBeFocused();

    // 3. Tab to the Sign out button
    await page.keyboard.press('Tab');
    const signOutButton = page.getByRole('button', { name: 'Sign out' });
    await expect(signOutButton).toBeFocused();
  });
});
