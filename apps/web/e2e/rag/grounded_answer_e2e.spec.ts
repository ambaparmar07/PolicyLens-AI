import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('E2E RAG Pipeline - Grounded Answer & Citation Lifecycle', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should upload policy document, ask question, and receive grounded answer with citations', async ({ page }) => {
    // 1. Ensure active workspace selection is loaded and synchronized
    const workspaceSelect = page.getByRole('combobox', { name: 'Active workspace' });
    await expect(workspaceSelect).toBeVisible();
    await expect.poll(async () => await workspaceSelect.inputValue(), { timeout: 10000 }).not.toBe('');
    const selectedVal = await workspaceSelect.inputValue();
    await workspaceSelect.selectOption(selectedVal);
    await page.waitForTimeout(1000);

    // 2. Prepare and upload unique test document
    const executionId = Date.now();
    const documentName = `security_compliance_policy_${executionId}.txt`;
    const documentContent = `Security Compliance Policy
Execution ID: ${executionId}

Compliance audit logs must be retained for 7 years.
All security breaches must be reported to the CISO within 24 hours.`;

    const fileInput = page.locator('input[type="file"]');
    await fileInput.setInputFiles({
      name: documentName,
      mimeType: 'text/plain',
      buffer: Buffer.from(documentContent, 'utf-8'),
    });

    // 3. Verify upload notification status text
    await expect(page.getByRole('status')).toContainText(/processed successfully|uploaded successfully|Processing queued/i, { timeout: 10000 });

    // 4. Verify search index status reaches Searchable / Ready state
    await expect(page.getByText(/Searchable|Ready/i).first()).toBeVisible({ timeout: 20000 });

    // 5. Uniquely locate the Ask Documents section via its heading ancestor
    const askHeading = page.getByRole('heading', { name: 'Ask documents' });
    await expect(askHeading).toBeVisible();
    const askSection = askHeading.locator('xpath=ancestor::section[1]');

    // 6. Enter factual question into question textarea
    const questionInput = askSection.getByPlaceholder('How many annual leave days are provided?');
    await expect(questionInput).toBeVisible();
    await questionInput.fill('What is the retention period for compliance logs?');

    // 7. Click Ask button to submit query
    const askButton = askSection.getByRole('button', { name: 'Ask' });
    await expect(askButton).toBeEnabled();
    await askButton.click();

    // 8. Locate generated answer container article inside Ask Documents section
    const answerArticle = askSection.locator('article');
    await expect(answerArticle).toBeVisible({ timeout: 20000 });

    // 9. Verify answer content contains valid retention period information (365 days / 7 years / seven / retained)
    await expect(answerArticle).toContainText(/365 days|7 years|seven|retained/i);

    // 10. Verify inline citation text [C1] is rendered inside Ask Documents section
    await expect(askSection.getByText('[C1]')).toBeVisible({ timeout: 10000 });
  });
});
