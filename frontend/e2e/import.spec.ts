import { expect, test } from '@playwright/test';

import { createAccount, registerAndLogin, todayIso } from './helpers';

test('CSV import wizard maps, reviews, and commits rows', async ({ page, request }) => {
  const user = await registerAndLogin(page, request);
  await createAccount(request, user);

  const csv = [
    'Date,Description,Amount',
    `${todayIso()},E2E COFFEE SHOP,-12.50`,
    `${todayIso()},E2E PAYROLL,2500.00`,
  ].join('\n');

  await page.goto('/import');
  await page.locator('#import-file').setInputFiles({
    name: 'e2e-import.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from(csv, 'utf-8'),
  });
  await page.getByRole('button', { name: /analyze|upload/i }).click();

  await expect(page.getByRole('heading', { name: 'Map the columns' })).toBeVisible();

  await page.getByRole('button', { name: 'Validate mapping' }).click();
  await expect(page.getByRole('heading', { name: 'Review before committing' })).toBeVisible();

  await page.getByRole('button', { name: /Import 2 rows/ }).click();
  await expect(page.getByRole('heading', { name: 'Import complete' })).toBeVisible();

  await page.goto('/transactions');
  await expect(page.getByText('E2E COFFEE SHOP')).toBeVisible();
  await expect(page.getByText('E2E PAYROLL')).toBeVisible();
});
