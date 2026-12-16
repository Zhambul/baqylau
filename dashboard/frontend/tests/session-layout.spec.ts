import { expect, test } from './fixtures';

test('late session links leave the session in place', async ({ page }) => {
  let release: () => void = () => {
    throw new Error('Missing session list gate');
  };
  const list = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route('**/sessionData', async (route) => {
    await list;
    await route.continue();
  });
  await page.goto('/#/s/fixture-active');
  const header = page.locator('.sticky-header');
  await expect(page.locator('.shead')).toBeVisible();
  const height = await header.evaluate(
    (node) => node.getBoundingClientRect().height,
  );
  release();
  await expect(page.locator('#attn a').first()).toBeVisible();
  expect(
    await header.evaluate((node) => node.getBoundingClientRect().height),
  ).toBe(height);
  await expect(page.locator('#top')).toHaveCSS('backdrop-filter', 'none');
});

test('one running command keeps the composer in place', async ({ page }) => {
  await page.goto('/#/s/fixture-active');
  await expect(page.locator('.composer')).toBeVisible();
  const positions = await page.locator('.runrow').evaluate((row) => {
    const composer = document.querySelector('.composer');
    row.replaceChildren();
    const before = composer?.getBoundingClientRect().top;
    const chip = document.createElement('span');
    chip.className = 'rchip';
    chip.textContent = 'running';
    row.append(chip);
    return [before, composer?.getBoundingClientRect().top];
  });
  expect(positions[1]).toBe(positions[0]);
});
