import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';

import { expect, test } from './fixtures';

async function checkContrast(page: Page): Promise<void> {
  const result = await new AxeBuilder({ page })
    .withRules(['color-contrast'])
    .analyze();
  expect(
    result.violations.flatMap((violation) =>
      violation.nodes.map((node) => [node.html, node.failureSummary]),
    ),
  ).toEqual([]);
}

test('shares the home page theme across devices and loads it before scripts run', async ({
  page,
  browser,
  fixtureBaseURL,
  request,
}) => {
  const phone = await browser.newPage({
    baseURL: fixtureBaseURL,
    viewport: { width: 390, height: 844 },
  });
  try {
    await Promise.all([page.goto('/'), phone.goto('/')]);
    const toggle = page.getByRole('button', { name: 'Switch to light mode' });
    await expect(toggle).toBeEnabled();
    await expect(phone.locator('#themebtn')).toBeEnabled();
    await toggle.focus();
    await page.keyboard.press('Space');
    await expect(phone.locator('html')).toHaveAttribute('data-theme', 'light');
    await expect(page.locator('#themebtn')).toBeFocused();
    await expect(phone.locator('#themebtn')).toBeInViewport();
    await expect(phone.locator('body')).toHaveCSS(
      'background-color',
      'rgb(245, 247, 250)',
    );
    const invalid = await request.post('/api/application/theme', {
      data: { theme: 'invalid' },
    });
    expect(invalid.ok()).toBe(false);
    for (const url of ['/', '/static/index.html']) {
      const html = await request.get(url);
      expect(await html.text()).toContain('data-theme="light"');
      expect(html.headers()['cache-control']).toBe('no-store');
    }
    const manifest = await request.get('/static/manifest.webmanifest');
    expect(await manifest.json()).toMatchObject({
      theme_color: '#f5f7fa',
      background_color: '#f5f7fa',
    });
    await page.reload();
    await expect(
      page.getByRole('button', { name: 'Switch to dark mode' }),
    ).toBeEnabled();
    await page.goto('/#/s/fixture-active');
    await expect(page.locator('.shead .proj')).toBeVisible();
    await expect(page.locator('#themebtn')).toHaveCount(0);
    const draft = page.getByRole('textbox', { name: 'message', exact: true });
    await draft.fill('Keep this draft');
    await phone.getByRole('button', { name: 'Switch to dark mode' }).click();
    await expect(draft).toHaveValue('Keep this draft');
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await expect(page.locator('.shead .proj')).toBeVisible();
  } finally {
    await phone.close();
  }
});

test('restores the saved theme when the server rejects a change', async ({
  page,
}) => {
  await page.route('**/api/application/theme', async (route) => {
    await route.fulfill({ status: 409, json: { error: 'Save failed' } });
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Switch to light mode' }).click();
  await expect(page.getByText('Could not save the theme')).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(
    page.getByRole('button', { name: 'Switch to light mode' }),
  ).toBeEnabled();
});

test('keeps light mode readable on the list, launch form, and session', async ({
  page,
}) => {
  await page.clock.setFixedTime(1_700_000_000_000);
  await page.goto('/');
  await page.getByRole('button', { name: 'Switch to light mode' }).click();
  await expect(
    page.getByRole('button', { name: 'Switch to dark mode' }),
  ).toBeEnabled();
  await expect(page.locator('.scard').first()).toBeVisible();
  await checkContrast(page);
  await page.getByRole('button', { name: '+ session' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await checkContrast(page);
  await page.getByRole('button', { name: 'cancel', exact: true }).click();
  await page.goto('/#/s/fixture-active');
  await expect(page.locator('.askcard .askqtext')).toBeVisible();
  await checkContrast(page);
  await page.goto('/#/stats');
  await expect(page.locator('.stats')).toBeVisible();
  await checkContrast(page);
  await page.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Harnesses' })).toBeVisible();
  await checkContrast(page);
});
