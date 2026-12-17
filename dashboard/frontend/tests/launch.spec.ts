import { expect, test } from './fixtures';

test('opens the session and its card before the launch request returns', async ({
  page,
}) => {
  let release!: () => void;
  const waiting = new Promise<void>((resolve) => {
    release = resolve;
  });
  let calls = 0;
  await page.route('**/api/sessions', async (route) => {
    calls++;
    await waiting;
    await route.fulfill({
      status: 202,
      json: { status: 'started', window_id: 'pending-window', reason: null },
    });
  });
  await page.goto('/');
  await page.getByRole('button', { name: '+ session', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'new session' });
  await dialog.getByLabel('directory').fill('/tmp');
  await dialog
    .getByRole('textbox', { name: 'first prompt' })
    .fill('Test immediate launch');
  const launch = dialog.getByRole('button', { name: 'launch', exact: true });
  await expect(launch).toBeEnabled();
  try {
    const duration = await launch.evaluate(
      (button) =>
        new Promise<number>((resolve) => {
          if (!(button instanceof HTMLButtonElement))
            throw new Error('Expected the launch button.');
          const start = performance.now();
          button.click();
          requestAnimationFrame(() => {
            const ready =
              document.querySelector('.shead .badge') &&
              document.querySelector('.stream .prompt');
            resolve(ready ? performance.now() - start : -1);
          });
        }),
    );
    expect(duration).toBeGreaterThanOrEqual(0);
    await expect(page.locator('.shead .badge')).toHaveText('starting session');
    await expect(page.locator('.stream .prompt')).toContainText(
      'Test immediate launch',
    );
    await expect(
      page.getByRole('button', { name: 'send', exact: true }),
    ).toBeDisabled();
    test.info().annotations.push({
      type: 'launch view (ms)',
      description: String(duration),
    });
    await page.getByRole('link', { name: 'baqylau' }).click();
    const card = page
      .locator('.scard')
      .filter({ hasText: 'Test immediate launch' });
    await expect(card).toBeVisible();
    await card.click();
    await expect(page.locator('.stream .prompt')).toHaveCount(1);
    expect(calls).toBe(1);
  } finally {
    release();
  }
});
