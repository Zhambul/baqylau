import { expect, test } from './fixtures';

test('shows a check only after the session confirms the send', async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 812 });
  let confirm: () => void = () => {
    throw new Error('Missing send request');
  };
  const confirmation = new Promise<void>((resolve) => {
    confirm = resolve;
  });
  await page.route('**/controls/send-text', async (route) => {
    await confirmation;
    await route.fulfill({ json: { request_id: 'send-one', status: 'sent' } });
  });
  await page.goto('/#/s/fixture-active');
  const text = 'Check this path.\n' + 'a'.repeat(100);
  await page.locator('textarea.cinput').fill(text);
  await page.getByRole('button', { name: 'send', exact: true }).click();
  const prompt = page.getByRole('group', { name: 'You', exact: true }).filter({
    hasText: 'Check this path.',
  });
  await expect(
    prompt.getByRole('img', { name: 'Waiting for confirmation' }),
  ).toBeVisible();
  confirm();
  const check = prompt.getByRole('img', { name: 'Sent', exact: true });
  await expect(check).toBeVisible();
  await expect(prompt).toHaveText(text);
  const body = await prompt.locator('.md').boundingBox();
  const mark = await check.boundingBox();
  if (!body || !mark) throw new Error('Missing message or check');
  expect(mark.x).toBeGreaterThan(body.x + body.width);
  expect(mark.x + mark.width).toBeLessThan(375);
});

test('keeps an unfinished message across an immediate reload', async ({
  page,
}) => {
  await page.goto('/#/s/fixture-active');

  const composer = page.locator('textarea.cinput');
  await composer.fill('Do not lose this unfinished message.');
  await page.reload();

  await expect(page.locator('textarea.cinput')).toHaveValue(
    'Do not lose this unfinished message.',
  );
});

test('keeps the input below the full-width feed while scrolling', async ({
  page,
}) => {
  await page.goto('/#/s/fixture-active');
  const composer = page.locator('.composer');
  await expect(composer).toBeInViewport({ ratio: 1 });
  const feed = page.locator('.stream');
  expect((await feed.boundingBox())?.width).toBe(
    (await composer.boundingBox())?.width,
  );
  const gap = () =>
    composer.evaluate(
      (node) => innerHeight - node.getBoundingClientRect().bottom,
    );
  expect(await gap()).toBeLessThan(24);
  await page.evaluate(() => {
    window.scrollTo(0, document.body.scrollHeight);
  });
  await expect(composer).toBeInViewport({ ratio: 1 });
  expect(await gap()).toBeLessThan(24);
  await page.locator('.cinput').fill('/');
  const menu = page.getByRole('listbox', { name: 'commands' });
  await expect(menu).toBeInViewport({ ratio: 1 });
  expect(
    await menu.evaluate((el) => el.getBoundingClientRect().bottom),
  ).toBeLessThan(
    await composer.evaluate((el) => el.getBoundingClientRect().top),
  );
});

test('grows the input and keeps the feed visible for long drafts', async ({
  page,
}) => {
  await page.goto('/#/s/fixture-active');

  const composer = page.locator('textarea.cinput');
  await composer.fill('One\nTwo\nThree\nFour\nFive');
  const draft = await composer.evaluate((el) => [
    el.clientHeight,
    el.scrollHeight,
  ]);
  expect(draft[0]).toBeGreaterThan(100);
  expect(draft[0]).toBe(draft[1]);
  await composer.fill(
    Array.from(
      { length: 40 },
      (_, index) => `Complete prompt line ${String(index + 1)}.`,
    ).join('\n'),
  );

  const size = await composer.evaluate((textarea) => ({
    clientHeight: textarea.clientHeight,
    overflowY: getComputedStyle(textarea).overflowY,
    scrollHeight: textarea.scrollHeight,
    viewportHeight: innerHeight,
  }));
  expect(size.clientHeight).toBeLessThan(size.viewportHeight / 2);
  expect(size.clientHeight).toBeLessThan(size.scrollHeight);
  expect(size.overflowY).toBe('auto');
  await expect(
    page.getByRole('button', { name: 'send', exact: true }),
  ).toBeInViewport();
});
