# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: ask-ai\grounded_answer.spec.ts >> E2E Ask AI Experience & Grounded Answers >> should render suggestions, trigger questions, support streaming, stop generation, copy answer, and citation details drawer
- Location: e2e\ask-ai\grounded_answer.spec.ts:9:7

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByRole('combobox', { name: 'Active workspace' })
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" with timeout 5000ms
  - waiting for getByRole('combobox', { name: 'Active workspace' })

```

```yaml
- main:
  - paragraph: Failed to fetch
  - link "Return to sign in":
    - /url: /sign-in
- alert
```

# Test source

```ts
  1  | import { test, expect } from '@playwright/test';
  2  | import { loginAsRole } from '../helpers/auth';
  3  | 
  4  | test.describe('E2E Ask AI Experience & Grounded Answers', () => {
  5  |   test.beforeEach(async ({ page }) => {
  6  |     await loginAsRole(page, 'Admin');
  7  |   });
  8  | 
  9  |   test('should render suggestions, trigger questions, support streaming, stop generation, copy answer, and citation details drawer', async ({ page }) => {
  10 |     // 1. Wait for workspaces to load
  11 |     const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
> 12 |     await expect(workspaceSelect).toBeVisible();
     |                                   ^ Error: expect(locator).toBeVisible() failed
  13 |     await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
  14 |     
  15 |     // 2. Select the first active workspace
  16 |     const selectedVal = await workspaceSelect.inputValue();
  17 |     await workspaceSelect.selectOption(selectedVal);
  18 |     await page.waitForTimeout(1000);
  19 | 
  20 |     // 3. Locate Ask AI Assistant section or suggested prompts
  21 |     // Verify that suggestion cards are visible when starting conversation
  22 |     const firstSuggestion = page.getByRole('button', { name: 'Summarize uploaded documents' });
  23 |     if (await firstSuggestion.isVisible()) {
  24 |       await firstSuggestion.click();
  25 |       
  26 |       // Stop generating should immediately be visible while answering is streaming/processing
  27 |       const stopBtn = page.getByRole('button', { name: /Stop/i });
  28 |       if (await stopBtn.isVisible()) {
  29 |         await stopBtn.click();
  30 |         await expect(page.getByText('Generation stopped.')).toBeVisible();
  31 |       }
  32 |     }
  33 | 
  34 |     // 4. Try custom message entry using keyboard shortcuts
  35 |     const newChatBtn = page.getByRole('button', { name: /New Conversation/i });
  36 |     if (await newChatBtn.isVisible()) {
  37 |       await newChatBtn.click();
  38 |     }
  39 | 
  40 |     const textarea = page.getByPlaceholder(/Ask a follow-up question/i);
  41 |     await expect(textarea).toBeVisible();
  42 |     await textarea.fill('Testing standard annual leaves');
  43 |     
  44 |     // Trigger Ctrl + Enter to submit
  45 |     await page.keyboard.press('Control+Enter');
  46 |     await page.waitForTimeout(1000);
  47 | 
  48 |     // Stop generation during streaming if active
  49 |     const stopBtn = page.getByRole('button', { name: /Stop/i });
  50 |     if (await stopBtn.isVisible()) {
  51 |       await stopBtn.click();
  52 |     }
  53 | 
  54 |     // 5. Verify Copy controls and Regenerate buttons exist on completed assistant cards
  55 |     const copyBtn = page.getByRole('button', { name: /Copy/i }).first();
  56 |     if (await copyBtn.isVisible()) {
  57 |       await copyBtn.click();
  58 |       await expect(page.getByText(/Copied!/i).first()).toBeVisible();
  59 |     }
  60 | 
  61 |     const regenBtn = page.getByRole('button', { name: /Regenerate/i }).first();
  62 |     if (await regenBtn.isVisible()) {
  63 |       await regenBtn.click();
  64 |       await page.waitForTimeout(500);
  65 |       const stopGeneratingBtn = page.getByRole('button', { name: /Stop/i });
  66 |       if (await stopGeneratingBtn.isVisible()) {
  67 |         await stopGeneratingBtn.click();
  68 |       }
  69 |     }
  70 |   });
  71 | });
  72 | 
```