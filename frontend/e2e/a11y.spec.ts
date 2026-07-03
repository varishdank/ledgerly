import AxeBuilder from '@axe-core/playwright';
import { expect, Page, test } from '@playwright/test';

import { registerAndLogin } from './helpers';

async function expectNoCriticalViolations(page: Page, context: string) {
  const results = await new AxeBuilder({ page }).analyze();
  const blocking = results.violations.filter(
    (violation) => violation.impact === 'critical' || violation.impact === 'serious',
  );
  expect(
    blocking.flatMap((v) =>
      v.nodes.map((n) => `[${v.impact}] ${v.id} at ${n.target.join(' ')}: ${v.help}`),
    ),
    `${context} axe violations`,
  ).toEqual([]);
}

test('login screen has no critical or serious axe violations', async ({ page }) => {
  await page.goto('/login');
  await expectNoCriticalViolations(page, 'login');
});

test('primary signed-in screens have no critical or serious axe violations', async ({
  page,
  request,
}) => {
  await registerAndLogin(page, request);

  for (const route of ['/', '/transactions', '/analytics', '/budgets', '/goals', '/import']) {
    await page.goto(route);
    await page.waitForLoadState('networkidle');
    await expectNoCriticalViolations(page, route);
  }

  await page.getByRole('button', { name: 'Dark mode' }).click();
  await page.waitForTimeout(500);
  for (const route of ['/', '/transactions']) {
    await page.goto(route);
    await page.waitForLoadState('networkidle');
    await expectNoCriticalViolations(page, `dark ${route}`);
  }
});
