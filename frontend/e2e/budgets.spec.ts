import { expect, test } from '@playwright/test';

import { categoryIdByName, createAccount, createTransaction, registerAndLogin } from './helpers';

test('setting a budget below current spend flags the category as overspent', async ({
  page,
  request,
}) => {
  const user = await registerAndLogin(page, request);
  const account = await createAccount(request, user);
  const groceries = await categoryIdByName(request, user, 'Groceries');
  await createTransaction(request, user, account.id, groceries, 8421, 'Whole Foods Market');

  await page.goto('/budgets');
  await page
    .getByRole('button', { name: /set a budget|new budget/i })
    .first()
    .click();

  await page.getByLabel('Category').selectOption({ label: 'Groceries' });
  await page.getByLabel(/Monthly limit/).fill('50');
  await page.getByRole('button', { name: 'Save budget' }).click();

  await expect(page.getByText('Overspent')).toBeVisible();
  await expect(page.getByText(/Groceries/)).toBeVisible();
});
