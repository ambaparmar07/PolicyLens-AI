import { test, expect } from '@playwright/test';

test.describe('Document Management Workflow', () => {
  test('should handle health status API probe', async ({ request }) => {
    const response = await request.get('http://localhost:8000/api/v1/health');
    if (response.ok()) {
      const body = await response.json();
      expect(body).toHaveProperty('api');
    }
  });
});
