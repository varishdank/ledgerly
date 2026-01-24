import { expect, test } from '@playwright/test';

import { registerAndLogin, todayIso } from './helpers';

test('creating a goal and logging a contribution updates progress', async ({ page, request }) => {
  await registerAndLogin(page, request);

  await page.goto('/goals');
  await page
    .getByRole('button', { name: /create your first goal|new goal/i })
    .first()
    .click();

  await page.getByLabel('Name').fill('Japan trip');
  await page.getByLabel(/Target/).fill('1000');
  await page.getByRole('button', { name: 'Create goal' }).click();

  await expect(page.getByText('Japan trip')).toBeVisible();
  await page.getByRole('button', { name: 'Add contribution' }).click();

  await page.getByLabel(/Amount/).fill('250');
  const dateInput = page.getByLabel('Date');
  await dateInput.fill(todayIso());
  await page.getByRole('button', { name: 'Log contribution' }).click();

  await expect(page.getByText('25%', { exact: true })).toBeVisible();
  await expect(page.getByText(/\$750\.00 to go/)).toBeVisible();
});
