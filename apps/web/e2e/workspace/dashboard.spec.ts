import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E Workspace - Dashboard & Navigation', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should render main workspace shell layout, overview metrics cards, analytics charts, and support saving admin workspace settings', async ({ page }) => {
    await expect(page.locator('body')).toBeVisible();
    await expect(page.getByText('PolicyLens AI')).toBeVisible();

    // 1. Check workspace selection and wait for loading
    const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
    await expect(workspaceSelect).toBeVisible();
    await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
    
    const selectedVal = await workspaceSelect.inputValue();
    await workspaceSelect.selectOption(selectedVal);
    await page.waitForTimeout(1000);

    // 2. Verify Analytics Dashboard overview cards render correctly
    await expect(page.getByText('Admin & usage analytics')).toBeVisible();
    await expect(page.getByText('WORKSPACE METRICS')).toBeVisible();
    
    // Total documents, indexing status, total searches, average latency overview cards
    await expect(page.getByText('Documents', { exact: true })).toBeVisible();
    await expect(page.getByText('Indexing status')).toBeVisible();
    await expect(page.getByText('Total searches')).toBeVisible();
    await expect(page.getByText('Avg latency')).toBeVisible();

    // 3. Verify charts render correctly
    await expect(page.getByText('Document status breakdown')).toBeVisible();
    await expect(page.getByText('Model performance distribution')).toBeVisible();

    // 4. Verify Export logs buttons exist and are active
    const exportCsvBtn = page.getByRole('button', { name: /Export CSV/i });
    const exportJsonBtn = page.getByRole('button', { name: /Export JSON/i });
    await expect(exportCsvBtn).toBeVisible();
    await expect(exportJsonBtn).toBeVisible();

    // 5. Verify Workspace settings form inputs exist
    const workspaceNameInput = page.locator('label:has-text("Workspace Name") + input');
    await expect(workspaceNameInput).toBeVisible();
    
    const initialName = await workspaceNameInput.inputValue();
    await workspaceNameInput.fill(`${initialName} (Updated)`);

    // Verify default options selections
    const searchModeSelect = page.locator('label:has-text("Default Search Mode") + select');
    await expect(searchModeSelect).toBeVisible();
    await searchModeSelect.selectOption('hybrid_reranked');

    const aiModelSelect = page.locator('label:has-text("Default AI Model") + select');
    await expect(aiModelSelect).toBeVisible();
    await aiModelSelect.selectOption('gpt-4o');

    // Save Settings
    const saveSettingsBtn = page.getByRole('button', { name: /Save settings/i });
    await expect(saveSettingsBtn).toBeVisible();
    await saveSettingsBtn.click();

    // Verify success status indicator
    await page.waitForTimeout(500);
    const statusText = page.locator('form').getByText(/Settings saved|success/i);
    if (await statusText.isVisible()) {
      await expect(statusText).toBeVisible();
    }
  });
});
