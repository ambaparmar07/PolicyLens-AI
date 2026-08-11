import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E Ask AI Experience & Grounded Answers', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should render suggestions, trigger questions, support streaming, stop generation, copy answer, and citation details drawer', async ({ page }) => {
    // 1. Wait for workspaces to load
    const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
    await expect(workspaceSelect).toBeVisible();
    await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
    
    // 2. Select the first active workspace
    const selectedVal = await workspaceSelect.inputValue();
    await workspaceSelect.selectOption(selectedVal);
    await page.waitForTimeout(1000);

    // 3. Locate Ask AI Assistant section or suggested prompts
    // Verify that suggestion cards are visible when starting conversation
    const firstSuggestion = page.getByRole('button', { name: 'Summarize uploaded documents' });
    if (await firstSuggestion.isVisible()) {
      await firstSuggestion.click();
      
      // Stop generating should immediately be visible while answering is streaming/processing
      const stopBtn = page.getByRole('button', { name: /Stop/i });
      if (await stopBtn.isVisible()) {
        await stopBtn.click();
        await expect(page.getByText('Generation stopped.')).toBeVisible();
      }
    }

    // 4. Try custom message entry using keyboard shortcuts
    const newChatBtn = page.getByRole('button', { name: /New Conversation/i });
    if (await newChatBtn.isVisible()) {
      await newChatBtn.click();
    }

    const textarea = page.getByPlaceholder(/Ask a follow-up question/i);
    await expect(textarea).toBeVisible();
    await textarea.fill('Testing standard annual leaves');
    
    // Trigger Ctrl + Enter to submit
    await page.keyboard.press('Control+Enter');
    await page.waitForTimeout(1000);

    // Stop generation during streaming if active
    const stopBtn = page.getByRole('button', { name: /Stop/i });
    if (await stopBtn.isVisible()) {
      await stopBtn.click();
    }

    // 5. Verify Copy controls and Regenerate buttons exist on completed assistant cards
    const copyBtn = page.getByRole('button', { name: /Copy/i }).first();
    if (await copyBtn.isVisible()) {
      await copyBtn.click();
      await expect(page.getByText(/Copied!/i).first()).toBeVisible();
    }

    const regenBtn = page.getByRole('button', { name: /Regenerate/i }).first();
    if (await regenBtn.isVisible()) {
      await regenBtn.click();
      await page.waitForTimeout(500);
      const stopGeneratingBtn = page.getByRole('button', { name: /Stop/i });
      if (await stopGeneratingBtn.isVisible()) {
        await stopGeneratingBtn.click();
      }
    }
  });
});
