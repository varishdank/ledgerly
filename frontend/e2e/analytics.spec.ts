import { expect, test } from '@playwright/test';

import { categoryIdByName, createAccount, createTransaction, registerAndLogin } from './helpers';

test('analytics report reflects filters and exports the filtered set', async ({
  page,
  request,
}) => {
  const user = await registerAndLogin(page, request);
  const account = await createAccount(request, user);
  const groceries = await categoryIdByName(request, user, 'Groceries');
  const salary = await categoryIdByName(request, user, 'Salary');
  await createTransaction(request, user, account.id, groceries, 8421, 'Analytics groceries');
  await createTransaction(request, user, account.id, salary, 620_000, 'Analytics payroll');

  await page.goto('/analytics?preset=this-month');
  await expect(page.getByRole('heading', { name: 'Where the money went' })).toBeVisible();
  const summary = page.getByRole('region', { name: 'Summary' });
  await expect(summary.getByText('$6,200.00')).toBeVisible();
  await expect(summary.getByText('$84.21').first()).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Groceries' })).toBeVisible();

  await page.getByLabel('Date range preset').selectOption('last-3');
  await expect(summary.getByText('$6,200.00')).toBeVisible();

  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export CSV' }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/ledgerly-transactions-.*\.csv$/);
});

test('income mode shows income breakdown, top transactions and insights', async ({
  page,
  request,
}) => {
  const user = await registerAndLogin(page, request);
  const account = await createAccount(request, user);
  const salary = await categoryIdByName(request, user, 'Salary');
  const groceries = await categoryIdByName(request, user, 'Groceries');
  await createTransaction(request, user, account.id, salary, 620_000, 'Analytics salary');
  await createTransaction(request, user, account.id, groceries, 8421, 'Analytics groceries');

  await page.goto('/analytics?preset=this-month&kind=income');
  await expect(page.getByRole('heading', { name: 'Income by category' }).first()).toBeVisible();
  await expect(page.getByText('total income', { exact: true })).toBeVisible();
  await expect(page.getByText('Analytics salary').first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Top transactions' })).toBeVisible();
  await expect(page.getByText('Income by category — comparison')).toBeVisible();
});

test('saved preset can be reapplied and deleted', async ({ page, request }) => {
  const user = await registerAndLogin(page, request);
  await createAccount(request, user);

  await page.goto('/analytics');
  await page.getByLabel('Date range preset').selectOption('last-6');
  await page.getByRole('button', { name: '+ Save current filters' }).click();
  await page.getByLabel('Preset name').fill('Half year');
  await page.getByRole('button', { name: 'Save preset' }).click();
  await expect(page.getByRole('button', { name: 'Half year', exact: true })).toBeVisible();

  await page.getByLabel('Date range preset').selectOption('this-month');
  await expect(page.getByLabel('Date range preset')).toHaveValue('this-month');

  await page.getByRole('button', { name: 'Half year', exact: true }).click();
  await expect(page.getByLabel('Date range preset')).toHaveValue('last-6');

  await page.getByRole('button', { name: 'Delete preset Half year' }).click();
  await expect(page.getByRole('button', { name: 'Half year', exact: true })).toHaveCount(0);
});
