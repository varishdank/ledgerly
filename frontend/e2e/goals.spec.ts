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

test('monthly cadence suggests an amount, prompts when due, and dismisses', async ({
  page,
  request,
}) => {
  const user = await registerAndLogin(page, request);

  const deadline = new Date();
  deadline.setDate(deadline.getDate() + 60);

  await page.goto('/goals');
  await page
    .getByRole('button', { name: /create your first goal|new goal/i })
    .first()
    .click();
  await page.getByLabel('Name').fill('Rainy day fund');
  await page.getByLabel(/Target/).fill('1200');
  await page.getByLabel(/Deadline/).fill(deadline.toISOString().slice(0, 10));
  await page.getByLabel('Contribution reminders').selectOption('monthly');
  await page.getByRole('button', { name: 'Create goal' }).click();

  await expect(page.getByText(/Suggested \$.*\/ month/)).toBeVisible();
  await expect(page.getByText('Time for a contribution.')).toHaveCount(0);

  const goalsResponse = await request.get('/api/v1/goals', {
    headers: { Authorization: `Bearer ${user.accessToken}` },
  });
  const [goal] = await goalsResponse.json();
  const lastMonth = new Date();
  lastMonth.setDate(1);
  lastMonth.setMonth(lastMonth.getMonth() - 1);
  lastMonth.setDate(15);
  const contribution = await request.post(`/api/v1/goals/${goal.id}/contributions`, {
    headers: { Authorization: `Bearer ${user.accessToken}` },
    data: {
      amount_minor: 10_000,
      contributed_on: lastMonth.toISOString().slice(0, 10),
    },
  });
  expect(contribution.status()).toBe(201);

  await page.goto('/goals');
  await expect(page.getByText('Time for a contribution.')).toBeVisible();

  await page.goto('/');
  await expect(page.getByText('Time for a goal contribution')).toBeVisible();

  await page.goto('/goals');
  await page.getByRole('button', { name: 'Remind me later' }).click();
  await expect(page.getByText('Time for a contribution.')).toHaveCount(0);
});

test('editing goal details from the log dialog opens above it and saves back to the dialog', async ({
  page,
  request,
}) => {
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

  await page.getByRole('button', { name: 'View log' }).click();
  await expect(page.getByRole('button', { name: 'Edit details' })).toBeVisible();

  await page.getByRole('button', { name: 'Edit details' }).click();

  const editDialog = page.getByRole('dialog', { name: /Edit goal/ });
  await expect(editDialog).toBeVisible();
  await editDialog.getByLabel('Name').fill('Kyoto trip');
  await editDialog.getByRole('button', { name: 'Save changes' }).click();

  await expect(page.getByRole('dialog', { name: /Kyoto trip/ })).toBeVisible();
  await page.keyboard.press('Escape');
});
