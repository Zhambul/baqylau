import { expect, test } from './fixtures';

const week = {
  session_count: 2,
  sessions_with_tokens: 1,
  active_session_count: 0,
  finished_session_count: 2,
  token_count: 905_000_001,
  cost_in_usd: 2.14,
  estimated_cost_in_usd: 2.14,
  unpriced_token_count: 0,
  error_count: 0,
  projects: [
    { working_directory: '/work/repo', name: 'repo', session_count: 2 },
  ],
};
const month = {
  ...week,
  session_count: 3,
  sessions_with_tokens: 2,
  finished_session_count: 3,
  token_count: 905_000_002,
  cost_in_usd: 2.15,
  error_count: 1,
  projects: [{ ...week.projects[0], session_count: 3 }],
};
const all = {
  ...month,
  token_count: 2_500_000_000,
  unpriced_token_count: 1_594_999_998,
  session_count: 4,
  finished_session_count: 4,
  sessions_with_tokens: 3,
  projects: [{ ...week.projects[0], session_count: 4 }],
};
const day = '2026-03-08';
const insights = {
  generated_at: 1_772_928_000,
  local_date: day,
  total_session_count: 4,
  last_seven_days: week,
  last_thirty_days: month,
  all_time: all,
  projects: [
    {
      ...all,
      name: 'repo',
      working_directory: '/work/repo',
      daily_sessions: [],
    },
  ],
  daily_sessions: [{ date: day, session_count: 1 }],
  hourly_sessions: [],
};

test('shows exact totals in each period and keeps the last good data on a failed refresh', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.clock.install();
  let failed = false;
  await page.route('**/api/insights', async (route) => {
    if (failed) await route.fulfill({ status: 503 });
    else await route.fulfill({ json: insights });
  });
  await page.goto('/#/stats');
  const tokens = page.locator('.statgrid .gold');
  const cost = page.locator('.statgrid .cost');
  await expect(tokens).toHaveText('905,000,001');
  await expect(cost).toHaveText('≈$2.14');
  await expect(page.locator('.scope')).toContainText('1 of 2 sessions');
  await expect(page.locator('.heat rect').last()).toBeInViewport();
  await expect(page.locator('.heat rect title').last()).toHaveText(
    '1 session on 2026-03-08',
  );
  await page.getByRole('button', { name: '30 days' }).click();
  await expect(tokens).toHaveText('905,000,002');
  await expect(cost).toHaveText('≈$2.15');
  await expect(page.locator('.pbval')).toHaveText('3');
  await expect(page.locator('.statgrid .neg')).toHaveText('1');
  await expect(page.locator('.projcard .cost')).toHaveText('≈$2.15');
  const allTime = page.getByRole('button', { name: 'all time' });
  await allTime.click();
  await expect(allTime).toHaveAttribute('aria-pressed', 'true');
  await expect(tokens).toHaveText('2,500,000,000');
  await expect(page.locator('.scope')).toContainText(
    'No price for 1,594,999,998 tokens.',
  );
  expect(
    await tokens.evaluate((node) => node.scrollWidth <= node.clientWidth),
  ).toBe(true);
  failed = true;
  await page.clock.fastForward(61_000);
  await expect(page.getByText('Update failed')).toBeVisible();
  await expect(tokens).toHaveText('2,500,000,000');
  failed = false;
  await page.clock.fastForward(61_000);
  await expect(page.getByText('Update failed')).toHaveCount(0);
  await expect(allTime).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: '7 days' }).click();
  await expect(tokens).toHaveText('905,000,001');
  await expect(page.locator('.statgrid .neg')).toHaveCount(0);
});

test('distinguishes an unknown price from a reported zero cost', async ({
  page,
}) => {
  const unknown = {
    ...week,
    cost_in_usd: null,
    estimated_cost_in_usd: 0,
    unpriced_token_count: week.token_count,
  };
  const free = { ...month, cost_in_usd: 0, estimated_cost_in_usd: 0 };
  await page.route('**/api/insights', (route) =>
    route.fulfill({
      json: { ...insights, last_seven_days: unknown, last_thirty_days: free },
    }),
  );
  await page.goto('/#/stats');
  const cost = page.locator('.statgrid .cost');
  await expect(cost).toHaveText('—');
  await expect(page.locator('.scope')).toContainText(
    'No price for 905,000,001 tokens.',
  );
  await page.getByRole('button', { name: '30 days' }).click();
  await expect(cost).toHaveText('$0.00');
  await expect(page.locator('.scope')).not.toContainText('No price');
  await page.getByRole('button', { name: 'all time' }).click();
  await expect(page.locator('.statgrid')).toContainText('partial cost');
});
