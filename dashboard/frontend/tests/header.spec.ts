import { expect, test } from './fixtures';

test.use({ hasTouch: true, isMobile: true });

test('keeps session links below the header after scrolling and rotation', async ({
  page,
}) => {
  await page.setViewportSize({ width: 768, height: 1024 });
  await page.goto('/#/s/fixture-active');
  await expect(page.locator('#sessact .sstop').first()).toBeVisible();
  await expect(page.locator('#attn a').first()).toBeVisible();
  await expect(page.locator('meta[name="viewport"]')).toHaveAttribute(
    'content',
    /viewport-fit=contain/,
  );
  for (const selector of ['#top', '#attn']) {
    await expect(page.locator(selector)).toHaveCSS('backdrop-filter', 'none');
  }
  await page.addStyleTag({ content: '#view { min-height: 250vh }' });
  for (const width of [768, 1194, 834]) {
    await page.setViewportSize({ width, height: width === 1194 ? 834 : 1100 });
    await page.evaluate(() => {
      window.scrollTo(0, 400);
    });
    await expect
      .poll(() =>
        page.evaluate(() => {
          const header = document
            .querySelector('#top')
            ?.getBoundingClientRect();
          const links = document
            .querySelector('#attn')
            ?.getBoundingClientRect();
          return (
            window.scrollY > 0 &&
            header !== undefined &&
            links !== undefined &&
            header.top >= 0 &&
            header.bottom === links.top &&
            links.bottom < window.innerHeight &&
            document.documentElement.scrollWidth <= window.innerWidth
          );
        }),
      )
      .toBe(true);
    await page.locator('#attn a').first().click({ trial: true });
  }
});
