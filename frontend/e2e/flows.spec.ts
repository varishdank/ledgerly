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
  await expect(page.getByRole('button', { name: 'Next month' })).toBeDisabled();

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

test('expired session redirects to login with a friendly message', async ({ page, request }) => {
  await registerAndLogin(page, request);

  // Simulate the server rejecting the session: data calls 401 and the
  // refresh cookie can no longer mint a new access token.
  await page.route('**/api/v1/transactions*', (route) =>
    route.fulfill({
      status: 401,
      contentType: 'application/json',
      body: JSON.stringify({
        error: { code: 'session_revoked', message: 'Session is no longer valid.' },
      }),
    }),
  );
  await page.route('**/api/v1/auth/refresh', (route) =>
    route.fulfill({
      status: 401,
      contentType: 'application/json',
      body: JSON.stringify({
        error: { code: 'invalid_token', message: 'Session is no longer valid.' },
      }),
    }),
  );

  await page.getByRole('link', { name: 'Transactions' }).click();

  await expect(page).toHaveURL(/\/login\?.*reason=expired/);
  await expect(page.getByText('Your session expired. Please sign in again.')).toBeVisible();
});

test('brand-new user dashboard hides insights and averages panels', async ({ page, request }) => {
  await registerAndLogin(page, request);

  await expect(page.getByText('Your ledger is a blank canvas')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Insights' })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Last 12 months at a glance' })).toHaveCount(0);
});

test('credit card balance is labelled Owed', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('button', { name: 'Use the demo account' }).click();
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.waitForURL((url) => !url.pathname.includes('/login'));

  await page.goto('/accounts');
  await expect(page.getByText(/Owed £/)).toBeVisible();
});

test('keyboard shortcuts: N opens quick-add, / focuses search', async ({ page, request }) => {
  const user = await registerAndLogin(page, request);
  const account = await createAccount(request, user);
  expect(account.id).toBeTruthy();

  await page.goto('/transactions');
  await expect(page.locator('#transaction-search')).toBeVisible();
  await page.keyboard.press('/');
  await expect(page.locator('#transaction-search')).toBeFocused();

  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await expect
    .poll(() => page.evaluate(() => document.activeElement?.id))
    .not.toBe('transaction-search');
  await page.keyboard.press('n');
  await expect(page.getByRole('dialog', { name: /New transaction/ })).toBeVisible();

  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: /New transaction/ })).toHaveCount(0);
});

test('overview Add transaction and N shortcut open quick-add on Transactions', async ({
  page,
  request,
}) => {
  const user = await registerAndLogin(page, request);
  await createAccount(request, user);

  await page.keyboard.press('n');
  await expect(page).toHaveURL(/\/transactions/);
  await expect(page.getByRole('dialog', { name: /New transaction/ })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: /New transaction/ })).toHaveCount(0);

  await page.goto('/');
  await page.getByRole('link', { name: /Add transaction/ }).click();
  await expect(page).toHaveURL(/\/transactions/);
  await expect(page.getByRole('dialog', { name: /New transaction/ })).toBeVisible();
});

test('sign out everywhere revokes the session and lands on login', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('button', { name: 'Use the demo account' }).click();
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.waitForURL((url) => !url.pathname.includes('/login'));

  await page.goto('/settings');
  await page.getByRole('button', { name: 'Sign out everywhere' }).first().click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Sign out everywhere' }).click();

  await expect(page).toHaveURL(/\/login\?.*signedOut=all/);
  await expect(page.getByText('All sessions were signed out')).toBeVisible();
});

test('dragging a category by its handle reorders it', async ({ page, request }) => {
  const user = await registerAndLogin(page, request);
  const bearer = { Authorization: `Bearer ${user.accessToken}` };
  for (const name of ['Alpha Cat', 'Beta Cat']) {
    const created = await request.post('/api/v1/categories', {
      headers: bearer,
      data: { name, kind: 'expense' },
    });
    expect(created.status(), await created.text()).toBe(201);
  }

  await page.goto('/categories');
  await page.getByText('Beta Cat').waitFor();

  const handleBox = await page.getByRole('button', { name: 'Reorder Beta Cat' }).boundingBox();
  const alphaBox = await page.locator('li', { hasText: 'Alpha Cat' }).first().boundingBox();
  expect(handleBox).toBeTruthy();
  expect(alphaBox).toBeTruthy();

  await page.mouse.move(handleBox!.x + handleBox!.width / 2, handleBox!.y + handleBox!.height / 2);
  await page.mouse.down();
  await page.mouse.move(alphaBox!.x + alphaBox!.width / 2, alphaBox!.y + alphaBox!.height / 2, {
    steps: 25,
  });
  await page.mouse.up();
  await page.waitForTimeout(2000);

  const list = await request.get('/api/v1/categories', { headers: bearer }).then((r) => r.json());
  const names = list
    .filter((c: { kind: string }) => c.kind === 'expense')
    .map((c: { name: string }) => c.name);
  expect(names.indexOf('Beta Cat')).toBeLessThan(names.indexOf('Alpha Cat'));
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
