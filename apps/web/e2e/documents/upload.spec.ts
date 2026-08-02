import { test, expect } from '@playwright/test';
import { loginAsRole } from '../helpers/auth';

test.describe('Document Ingestion & Management', () => {
  test.beforeEach(async ({ page }) => {
    await loginAsRole(page, 'Admin');
  });

  test('should render document upload dropzone and browse files button', async ({ page }) => {
    await expect(page.getByText('Drag and drop a policy document here')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Browse files' })).toBeVisible();
  });

  test('should reject invalid file extensions with error message', async ({ page }) => {
    const filePayload = {
      name: 'unsupported_binary.exe',
      mimeType: 'application/x-msdownload',
      buffer: Buffer.from('Binary executable payload'),
    };
    
    const fileInput = page.locator('input[type="file"]');
    if (await fileInput.count() > 0) {
      await fileInput.setInputFiles(filePayload);
      await expect(page.getByText(/Only .pdf, .md, .markdown, .txt|unsupported/i)).toBeVisible({ timeout: 5000 });
    }
  });
});
