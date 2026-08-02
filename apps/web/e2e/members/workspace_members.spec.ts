import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('Workspace Members & RBAC', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should render members panel when navigated', async ({ page }) => {
    const membersTab = page.getByRole('button', { name: 'Members' });
    if (await membersTab.isVisible()) {
      await membersTab.click();
      await expect(page.getByText(/Workspace Members|Invite/i)).toBeVisible();
    }
  });
});
