import { APIRequestContext, Page, expect } from '@playwright/test';

export interface TestUser {
  email: string;
  password: string;
  accessToken: string;
}

export function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

/**
 * Registers a fresh user through the API (same origin as the SPA) so each
 * spec starts from a clean, isolated ledger, then signs in through the UI.
 */
export async function registerAndLogin(page: Page, request: APIRequestContext): Promise<TestUser> {
  const suffix = `${Date.now()}-${Math.floor(Math.random() * 1_000_000)}`;
  const email = `e2e-${suffix}@ledgerly.app`;
  const password = 'E2ePassword123!';

  const response = await request.post('/api/v1/auth/register', {
    data: {
      display_name: 'E2E Tester',
      email,
      password,
      base_currency: 'USD',
      timezone: 'UTC',
    },
  });
  expect(response.status(), await response.text()).toBe(201);
  const body = await response.json();
  const accessToken = body.access_token as string;

  await page.goto('/login');
  await page.getByLabel('Email').fill(email);
  await page.getByRole('textbox', { name: 'Password' }).fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).not.toHaveURL(/\/login/);

  return { email, password, accessToken };
}

export async function createAccount(
  request: APIRequestContext,
  user: TestUser,
  name = 'Everyday Checking',
): Promise<{ id: string; name: string }> {
  const response = await request.post('/api/v1/accounts', {
    headers: { Authorization: `Bearer ${user.accessToken}` },
    data: { name, type: 'checking' },
  });
  expect(response.status(), await response.text()).toBe(201);
  return response.json();
}

export async function categoryIdByName(
  request: APIRequestContext,
  user: TestUser,
  name: string,
): Promise<string> {
  const response = await request.get('/api/v1/categories', {
    headers: { Authorization: `Bearer ${user.accessToken}` },
  });
  expect(response.status()).toBe(200);
  const categories = (await response.json()) as { id: string; name: string }[];
  const category = categories.find((item) => item.name === name);
  expect(category, `category ${name} seeded`).toBeTruthy();
  return category!.id;
}

export async function createTransaction(
  request: APIRequestContext,
  user: TestUser,
  accountId: string,
  categoryId: string,
  amountMinor: number,
  description: string,
): Promise<void> {
  const response = await request.post('/api/v1/transactions', {
    headers: { Authorization: `Bearer ${user.accessToken}` },
    data: {
      account_id: accountId,
      category_id: categoryId,
      amount_minor: amountMinor,
      transaction_date: todayIso(),
      description,
    },
  });
  expect(response.status(), await response.text()).toBe(201);
}
