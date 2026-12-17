import { expect, test } from './fixtures';

test('uses the full chat width for prompts and replies', async ({ page }) => {
  await page.goto('/#/s/fixture-active');
  const feed = page.locator('.stream');
  const prompt = feed.locator('.msg.prompt').first();
  const reply = feed.locator('.msg.message').first();
  await expect(reply).toBeVisible();

  for (const width of [1920, 375]) {
    await page.setViewportSize({ width, height: 900 });
    const screenWidth = await page.evaluate(
      () => document.documentElement.clientWidth,
    );
    await expect(page.locator('#view')).toHaveCSS(
      'width',
      `${String(screenWidth)}px`,
    );
    const contentWidth = await feed.evaluate((element) => {
      const style = getComputedStyle(element);
      return (
        element.clientWidth -
        parseFloat(style.paddingLeft) -
        parseFloat(style.paddingRight)
      );
    });
    for (const message of [prompt, reply]) {
      await expect(message).toHaveCSS('width', `${String(contentWidth)}px`);
    }
    const rewind = await prompt.locator('.rw').boundingBox();
    const mark = await prompt.locator('.delivery').boundingBox();
    if (!rewind || !mark) throw new Error('Missing rewind button or check');
    expect(rewind.x).toBeGreaterThan(0);
    expect(rewind.x + rewind.width).toBeLessThanOrEqual(mark.x);
  }
});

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
