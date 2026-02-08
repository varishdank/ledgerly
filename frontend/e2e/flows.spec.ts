import { expect, test } from '@playwright/test';

import { categoryIdByName, createAccount, createTransaction, registerAndLogin } from './helpers';

test('demo login works and dark mode toggle persists', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('button', { name: 'Use the demo account' }).click();
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await expect(
    page.getByRole('heading', { name: /Good (morning|afternoon|evening)/ }),
  ).toBeVisible();

  await page.getByRole('button', { name: 'Dark mode' }).click();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.classList.contains('dark')))
    .toBe(true);

  await page.reload();
  await expect(
    page.getByRole('heading', { name: /Good (morning|afternoon|evening)/ }),
  ).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.classList.contains('dark')))
    .toBe(true);
});

test('deleting a transaction removes it and Undo restores it', async ({ page, request }) => {
  const user = await registerAndLogin(page, request);
  const account = await createAccount(request, user);
  const groceries = await categoryIdByName(request, user, 'Groceries');
  await createTransaction(request, user, account.id, groceries, 1234, 'Undo me transaction');

  await page.goto('/transactions');
  await expect(page.getByText('Undo me transaction')).toBeVisible();

  await page.getByRole('button', { name: 'Delete Undo me transaction' }).click();
  await expect(page.getByText('Undo me transaction')).toHaveCount(0);

  await page.getByRole('button', { name: 'Undo' }).click();
  await expect(page.getByText('Undo me transaction')).toBeVisible();
});
