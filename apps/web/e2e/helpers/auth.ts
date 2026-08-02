import { Page } from '@playwright/test';
import { SELECTORS } from './selectors';

export async function loginAsRole(page: Page, role: 'Owner' | 'Admin' | 'Member' | 'Viewer' = 'Admin'): Promise<void> {
  await page.goto('/sign-in');
  await page.getByRole('button', { name: role }).click();
  await page.waitForURL('**/', { timeout: 5000 });
}

export async function logout(page: Page): Promise<void> {
  await page.evaluate(() => {
    sessionStorage.clear();
    document.cookie = 'policylens_session=; Path=/; Max-Age=0';
  });
  await page.goto('/sign-in');
}
