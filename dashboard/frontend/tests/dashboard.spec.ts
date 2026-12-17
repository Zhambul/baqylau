import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';

import { expect, fixtureWorkingDirectory, test } from './fixtures';

const FIXTURE_TIME = 1_700_000_000_000;
// macOS patch releases can rasterize the same text with small edge differences.
const SCREENSHOT_MAX_DIFF_PIXEL_RATIO = 0.002;

test('shows the launch failure and keeps the draft for a retry', async ({
  page,
}) => {
  await page.route('**/api/sessions', async (route) => {
    await route.fulfill({
      status: 409,
      json: {
        status: 'rejected',
        window_id: null,
        reason: 'terminal launch failed',
      },
    });
  });
  await page.goto('/');
  await page.getByRole('button', { name: '+ session', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'new session' });
  await dialog
    .getByRole('textbox', { name: 'directory', exact: true })
    .fill('/tmp');
  await dialog
    .getByRole('textbox', { name: 'first prompt', exact: false })
    .fill('Keep this test draft.');
  await dialog.getByRole('button', { name: 'launch', exact: true }).click();
  await expect(
    dialog.getByText('terminal launch failed', { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByRole('textbox', { name: 'first prompt', exact: false }),
  ).toHaveValue('Keep this test draft.');
  await dialog.getByRole('button', { name: 'cancel', exact: true }).click();
  await page.getByRole('button', { name: '+ session', exact: true }).click();
  await expect(
    dialog.getByText('terminal launch failed', { exact: true }),
  ).toHaveCount(0);
});

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(FIXTURE_TIME);
});

function watchBrowserFailures(page: Page): readonly string[] {
  const failures: string[] = [];
  page.on('response', (response) => {
    if (response.status() >= 500)
      failures.push(`${String(response.status())} ${response.url()}`);
  });
  page.on('console', (message) => {
    const text = message.text();
    // WebKit ignores this Chromium viewport extension and reports the ignore
    // as a console error. Safari still uses the rest of the viewport contract.
    if (text.includes('interactive-widget') && text.includes('not recognized'))
      return;
    if (message.type() === 'error') failures.push(text);
  });
  page.on('pageerror', (error) => {
    failures.push(error.message);
  });
  return failures;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

async function expectAccessible(page: Page): Promise<void> {
  // The established design uses deliberately low-contrast tertiary metadata.
  // Keep that visual contract separate from structural accessibility failures.
  const scan = await new AxeBuilder({ page })
    .disableRules(['color-contrast'])
    .analyze();
  expect(
    scan.violations.filter(
      (violation) =>
        violation.impact === 'critical' || violation.impact === 'serious',
    ),
  ).toEqual([]);
}

test('loads the production shell and session list without browser failures', async ({
  page,
  request,
}) => {
  const failures = watchBrowserFailures(page);
  const response = await page.goto('/');

  expect(response?.status()).toBe(200);
  expect(response?.headers()['content-security-policy']).toContain(
    "script-src 'self' blob:",
  );
  await expect(page.getByRole('link', { name: 'baqylau' })).toBeVisible();
  const brandMark = page.locator('.brandmark');
  await expect(brandMark).toBeVisible();
  await expect(brandMark.locator('line')).toHaveCount(8);
  await expect(brandMark.locator('circle')).toHaveCount(11);
  const favicon = await request.get('/favicon.ico');
  expect(favicon.status()).toBe(200);
  expect(favicon.headers()['content-type']).toContain(
    'image/vnd.microsoft.icon',
  );
  expect((await favicon.body()).subarray(0, 4)).toEqual(
    Buffer.from([0, 0, 1, 0]),
  );
  await expect(page.getByText('2 sessions')).toBeVisible();
  await expect(
    page.locator('.scard').filter({ hasText: 'Frontend parity work' }),
  ).toBeVisible();
  const waiting = page.locator('.scard').filter({
    hasText: 'Waiting for subagent',
  });
  await expect(waiting).toHaveAttribute('data-tab', 'awaiting_background');
  await expect(waiting.locator('.badge')).toContainText('running');
  await expect(waiting.locator('.badge .st')).toHaveCSS(
    'background-color',
    'rgb(97, 175, 239)',
  );
  await expect(waiting.locator('.badge .st')).not.toHaveCSS(
    'background-color',
    'rgb(152, 195, 121)',
  );
  await expect(page.locator('#conn')).toHaveAttribute('data-on', '1');

  await expectAccessible(page);
  await expect(page).toHaveScreenshot('session-list.png', {
    fullPage: true,
    maxDiffPixelRatio: SCREENSHOT_MAX_DIFF_PIXEL_RATIO,
  });
  expect(failures).toEqual([]);
});

test('receives application changes without polling the snapshot endpoint', async ({
  page,
  request,
}) => {
  const failures = watchBrowserFailures(page);
  let applicationReads = 0;
  page.on('request', (browserRequest) => {
    const url = new URL(browserRequest.url());
    if (
      browserRequest.method() === 'GET' &&
      url.pathname === '/api/application'
    )
      applicationReads += 1;
  });

  await page.goto('/');
  await expect(page.getByRole('button', { name: '◉ alerts' })).toBeVisible();
  await expect.poll(() => applicationReads).toBe(0);

  const update = await request.post('/api/application/notifications', {
    data: { enabled: false },
  });
  expect(update.ok()).toBe(true);
  await expect(
    page.getByRole('button', { name: '○ alerts off' }),
  ).toBeVisible();

  await page.waitForTimeout(5_500);
  expect(applicationReads).toBe(0);
  expect(failures).toEqual([]);
});

test('recovers a launch after the hidden page loses its global stream', async ({
  page,
  request,
}) => {
  const failures = watchBrowserFailures(page);
  const listResponse = await request.get('/sessionData');
  expect(listResponse.ok()).toBe(true);
  const list: unknown = await listResponse.json();
  if (!isRecord(list) || !Array.isArray(list.sessions))
    throw new Error('the session list fixture is not an object');
  const sessions = list.sessions as unknown[];
  const source: unknown = sessions[0];
  if (!isRecord(source) || !isRecord(source.session))
    throw new Error('the session fixture is not an object');
  const sourceActors: unknown[] = Array.isArray(source.actors)
    ? (source.actors as unknown[])
    : [];

  await page.addInitScript(() => {
    type ControlledWindow = Window & {
      controlledEventSources?: ControlledEventSource[];
      setControlledVisibility?: (state: DocumentVisibilityState) => void;
      dropControlledGlobalStream?: () => void;
      emitControlledGlobalFrame?: (frame: unknown) => void;
    };

    class ControlledEventSource extends EventTarget {
      readonly url: string;
      onopen: ((event: Event) => void) | null = null;
      onerror: ((event: Event) => void) | null = null;
      closed = false;

      constructor(url: string | URL) {
        super();
        this.url = String(url);
        const controlled = window as ControlledWindow;
        controlled.controlledEventSources ??= [];
        controlled.controlledEventSources.push(this);
        setTimeout(() => {
          this.onopen?.(new Event('open'));
        }, 0);
      }

      close(): void {
        this.closed = true;
      }
    }

    const controlled = window as ControlledWindow;
    controlled.controlledEventSources = [];
    let visibility: DocumentVisibilityState = 'visible';
    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      get: () => visibility,
    });
    controlled.setControlledVisibility = (state) => {
      visibility = state;
      document.dispatchEvent(new Event('visibilitychange'));
    };
    controlled.dropControlledGlobalStream = () => {
      const stream = controlled.controlledEventSources?.find((candidate) =>
        candidate.url.includes('/sessionData/stream'),
      );
      if (stream === undefined)
        throw new Error('the global event stream did not open');
      stream.onerror?.(new Event('error'));
    };
    controlled.emitControlledGlobalFrame = (frame) => {
      const streams = controlled.controlledEventSources?.filter((candidate) =>
        candidate.url.includes('/sessionData/stream'),
      );
      const stream = streams?.at(-1);
      if (stream === undefined)
        throw new Error('the recovered global event stream did not open');
      stream.dispatchEvent(
        new MessageEvent('sessionData', { data: JSON.stringify(frame) }),
      );
    };
    Reflect.set(window, 'WebSocket', undefined);
    Reflect.set(window, 'EventSource', ControlledEventSource);
  });

  await page.route('**/api/sessions', async (route) => {
    if (route.request().method() !== 'POST') {
      await route.fallback();
      return;
    }
    await route.fulfill({
      status: 202,
      json: { status: 'started', window_id: 'fixture-window', reason: null },
    });
  });
  await page.goto('/');
  await expect(page.locator('#conn')).toHaveAttribute('data-on', '1');
  await page.evaluate(() => {
    const controlled = window as Window & {
      setControlledVisibility?: (state: DocumentVisibilityState) => void;
      dropControlledGlobalStream?: () => void;
    };
    controlled.setControlledVisibility?.('hidden');
    controlled.dropControlledGlobalStream?.();
    controlled.setControlledVisibility?.('visible');
  });
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          (
            window as Window & {
              controlledEventSources?: { url: string }[];
            }
          ).controlledEventSources?.filter((source) =>
            source.url.includes('/sessionData/stream'),
          ).length ?? 0,
      ),
    )
    .toBe(2);

  await page.evaluate((session: Record<string, unknown>) => {
    const controlled = window as Window & {
      emitControlledGlobalFrame?: (frame: unknown) => void;
    };
    controlled.emitControlledGlobalFrame?.({
      sessions: [{ ...session, state: 'finished', finished_at: Date.now() }],
      actors: [],
    });
  }, source.session);
  await expect(
    page.locator('.scard').filter({ hasText: 'Frontend parity work' }),
  ).toHaveCount(0);

  const workingDirectory = String(source.session.working_directory);
  await page.route('**/api/sessions', async (route) => {
    await route.fulfill({
      status: 202,
      json: {
        status: 'started',
        window_id: source.window_id,
        reason: null,
        working_directory: workingDirectory,
      },
    });
  });
  await page.getByRole('button', { name: '+ session' }).click();
  const dialog = page.getByRole('dialog', { name: 'new session' });
  await dialog.getByRole('button', { name: 'harness', exact: true }).click();
  await dialog.getByRole('option', { name: 'Codex' }).click();
  await dialog.getByLabel('directory').fill(`${workingDirectory}/../alias`);
  await dialog
    .getByPlaceholder(/what should .* start on\?/)
    .fill('Show the recovered session.');
  const launchResponse = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === '/api/sessions' &&
      response.request().method() === 'POST',
  );
  await dialog.getByRole('button', { name: 'launch', exact: true }).click();
  await launchResponse;
  await expect(page.getByText('starting session')).toBeVisible();
  await expect(page.getByText('automatic', { exact: true })).toHaveCount(0);
  await page
    .getByRole('textbox', { name: 'message', exact: true })
    .fill('Next step');
  await page.getByRole('link', { name: 'baqylau' }).click();
  const card = page
    .locator('.scard')
    .filter({ hasText: 'Show the recovered session.' });
  await expect(card).toHaveCount(1);
  await card.click();
  await expect(page.locator('.stream .prompt')).toHaveCount(1);

  await page.evaluate(
    (frame) => {
      const controlled = window as Window & {
        emitControlledGlobalFrame?: (frame: unknown) => void;
      };
      controlled.emitControlledGlobalFrame?.(frame);
    },
    { sessions: [source.session], actors: sourceActors },
  );

  await expect(page).toHaveURL(/#\/s\/fixture-active$/);
  await expect(page.locator('.shead .proj')).toHaveText('Frontend parity work');
  await expect(
    page.getByRole('textbox', { name: 'message', exact: true }),
  ).toHaveValue('Next step');
  await page.getByRole('link', { name: 'baqylau' }).click();
  await expect(card).toHaveCount(0);
  await expect(
    page.locator('.scard').filter({ hasText: 'Frontend parity work' }),
  ).toHaveCount(1);
  expect(failures).toEqual([]);
});

test('returns focus on Stop and closes with Ctrl+Q from an empty message box', async ({
  page,
}) => {
  await page.route('**/fixture-waiting/controls/interrupt', (route) =>
    route.fulfill({
      json: {
        request_id: 'stop-one',
        reason: null,
        status: 'acknowledged',
        restored_text: '',
        corroborated: true,
      },
    }),
  );
  await page.route('**/fixture-waiting/controls/close-session', (route) =>
    route.fulfill({
      json: { request_id: 'close-one', status: 'acknowledged', reason: null },
    }),
  );
  await page.goto('/#/s/fixture-waiting');
  const stop = page.getByRole('button', { name: '■ stop' });
  await stop.click();
  const message = page.getByRole('textbox', { name: 'message', exact: true });
  await expect(message).toBeFocused();
  await page.keyboard.type('next');
  await expect(stop).toBeEnabled();
  await page.keyboard.press('Control+q');
  await expect(message).toHaveValue('next');
  await message.clear();
  await page.keyboard.press('Control+q');
  await expect(page).toHaveURL(/#\/$/);
});

test('Ctrl+Q closes after a click on a reply and protects drafts and attachments', async ({
  page,
}) => {
  let closes = 0;
  await page.route('**/fixture-active/controls/close-session', (route) => {
    closes++;
    return route.fulfill({
      json: { request_id: 'close-one', status: 'acknowledged', reason: null },
    });
  });
  await page.goto('/#/s/fixture-active');
  const message = page.getByRole('textbox', { name: 'message', exact: true });
  const reply = page.locator('.msg.message .md').first();
  await expect(page.getByRole('button', { name: '✕ close' })).toBeEnabled();
  await message.fill('unsent message');
  await reply.click();
  await expect(message).not.toBeFocused();
  await page.keyboard.press('Control+q');
  await expect(message).toHaveValue('unsent message');
  await message.clear();

  await page.route('**/api/application/uploads', (route) =>
    route.fulfill({
      json: {
        path: '/tmp/test.txt',
        name: 'test.txt',
        mime: 'text/plain',
        is_image: false,
      },
    }),
  );
  await page.locator('.composer .attach-input').setInputFiles({
    name: 'test.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('test'),
  });
  const remove = page.getByTitle('remove attachment');
  await expect(remove).toBeVisible();
  await reply.click();
  await page.keyboard.press('Control+q');
  await remove.click();
  await reply.click();
  await expect(message).not.toBeFocused();
  await expect(message).toHaveValue('');
  expect(closes).toBe(0);
  await page.keyboard.press('Control+q');
  await expect(page).toHaveURL(/#\/$/);
  expect(closes).toBe(1);
});

test('focuses the message box and scrolls long drafts without a scrollbar', async ({
  page,
}) => {
  await page.goto('/#/s/fixture-active');
  const message = page.getByRole('textbox', { name: 'message', exact: true });
  await expect(message).toBeFocused();
  await page.keyboard.press('Control+Shift+ArrowRight');
  await expect(page).toHaveURL(/#\/s\/fixture-waiting$/);
  await expect(message).toBeFocused();
  await page.keyboard.insertText('a long line of text\n'.repeat(60));
  await expect(message).toHaveCSS('scrollbar-width', 'none');
  expect(
    await message.evaluate((input) => {
      input.scrollTop = input.scrollHeight;
      return input.scrollTop;
    }),
  ).toBeGreaterThan(0);
});

test('keeps activity details readable and expandable', async ({ page }) => {
  const failures = watchBrowserFailures(page);
  await page.goto('/#/s/fixture-active');

  const modes = page.getByLabel('feed density');
  const selected = modes.getByRole('button', { pressed: true });
  await expect(selected).toBeEnabled();
  await expect(selected).toHaveText('focus');
  const saved = page.waitForResponse('**/application/view-mode');
  await modes.getByRole('button', { name: 'standard' }).click();
  expect((await saved).ok()).toBe(true);
  await expect(selected).toHaveText('standard');

  await page.goto('/#/s/fixture-waiting');
  await expect(selected).toHaveText('focus');
  await expect(selected).toBeEnabled();
  await page.goto('/#/s/fixture-active');
  await expect(selected).toHaveText('standard');

  const queued = page.locator('.msg.prompt.queued');
  await expect(queued).toContainText('show this complete queued message');
  await expect(queued.locator('.qbadge')).toHaveText('⧗ queued');
  const delivered = page.locator('.msg.prompt').filter({
    hasText: 'Check the current frontend and preserve its design.',
  });
  await expect(
    delivered.getByRole('img', { name: 'Delivered to the session' }),
  ).toBeVisible();
  await expect(delivered).not.toContainText(/\bsent\b/i);
  await expect(page.locator('.msg.message .delivery')).toHaveCount(0);

  const edit = page.locator('.blk').filter({
    has: page.locator('.bchips', {
      hasText: 'Edit(dashboard/frontend/src/app/App.svelte)',
    }),
  });
  await expect(edit).toHaveAttribute('data-open', '0');
  await edit.locator('.bhead').click();
  await expect(edit).toHaveAttribute('data-open', '1');
  await expect(edit.locator('.tdiff')).toContainText('typed shell');

  const summaries = page.locator('.vsum');
  for (let index = 0; index < (await summaries.count()); index += 1)
    await summaries.nth(index).click();
  const longCommand = page.locator('.blk').filter({
    hasText: 'every-frontend-operation',
  });
  await expect(longCommand).toHaveAttribute('data-open', '0');
  await longCommand.locator('.bhead').click();
  await expect(longCommand).toHaveAttribute('data-open', '1');
  const summary = longCommand.locator('.bsum');
  await expect(summary).toContainText('every-frontend-operation');
  await expect(summary).toHaveCSS('white-space', 'pre-wrap');
  await expect(summary).toHaveCSS('text-overflow', 'clip');

  const toolSearch = page.locator('.blk').filter({
    has: page.locator('.operation-label', { hasText: 'ToolSearch' }),
  });
  await expect(toolSearch).toHaveAttribute('data-open', '0');
  await toolSearch.locator('.bhead').click();
  await expect(toolSearch).toHaveAttribute('data-open', '1');
  await expect(toolSearch.locator('.bbody')).toContainText(
    '→ loaded tool: Monitor',
  );
  await expect(toolSearch.locator('.bbody')).toContainText(
    '→ loaded tool: TaskOutput',
  );

  const webSearch = page.locator('.blk').filter({
    has: page.locator('.operation-label', { hasText: 'WebSearch' }),
  });
  await webSearch.locator('.bhead').click();
  await expect(webSearch.locator('.bbody')).toContainText('one result');

  const webFetch = page.locator('.blk').filter({
    has: page.locator('.operation-label', { hasText: 'WebFetch' }),
  });
  await webFetch.locator('.bhead').click();
  await expect(webFetch.locator('.bbody')).toContainText('Example Domain page');

  const browser = page.locator('.blk').filter({
    has: page.locator('.operation-label', { hasText: 'Browser' }),
  });
  await expect(browser.locator('.bsum')).toContainText(
    'Refresh the fixture application',
  );
  await expect(browser).toHaveAttribute('data-open', '0');
  await browser.locator('.bhead').click();
  await expect(browser).toHaveAttribute('data-open', '1');
  await expect(browser.locator('.bbody')).toContainText('link "baqylau"');

  const compaction = page
    .locator('.blk')
    .filter({ hasText: 'Context compacted · 82,000 → 12,000 tokens' });
  await expect(compaction).toHaveAttribute('data-open', '0');
  await compaction.locator('.bhead').click();
  await expect(compaction).toHaveAttribute('data-open', '0');
  await expect(compaction.locator('.bbody')).toHaveCount(0);

  const webSearchLabel = webSearch.locator('.operation-label');
  const background = page.locator('.operation-label', {
    hasText: 'background',
  });
  await expect(webSearchLabel).toHaveCSS('font-weight', '500');
  await expect(background).toHaveCSS('font-weight', '500');
  const labelStyles = await Promise.all(
    [webSearchLabel, background].map((label) =>
      label.evaluate((element) => {
        const style = getComputedStyle(element);
        return { color: style.color, background: style.backgroundColor };
      }),
    ),
  );
  expect(labelStyles[0]?.color).toBe(labelStyles[1]?.color);
  expect(labelStyles[0]?.color).not.toBe('rgb(20, 22, 28)');
  expect(
    labelStyles.every((style) => style.background === 'rgba(0, 0, 0, 0)'),
  ).toBe(true);

  const backgroundRow = page.locator('.ol').filter({ has: background });
  const markerOffset = await backgroundRow.evaluate((row) => {
    const marker = row.querySelector<HTMLElement>('.anmark');
    if (marker === null)
      throw new Error('the background row has no status dot');
    const rowBounds = row.getBoundingClientRect();
    const markerBounds = marker.getBoundingClientRect();
    const rowCenter = rowBounds.top + rowBounds.height / 2;
    const markerCenter = markerBounds.top + markerBounds.height / 2;
    return Math.abs(rowCenter - markerCenter);
  });
  expect(markerOffset).toBeLessThanOrEqual(1);

  expect(failures).toEqual([]);
});

test('loads older activity when the feed bottom enters the viewport', async ({
  page,
  request,
}) => {
  const failures = watchBrowserFailures(page);
  const initialResponse = await request.get(
    '/sessionData/fixture-active/entries?limit=40',
  );
  expect(initialResponse.ok()).toBe(true);
  const initialPage: unknown = await initialResponse.json();
  if (!isRecord(initialPage))
    throw new Error('the entry fixture is not an object');

  await page.addInitScript((fixture: Record<string, unknown>) => {
    const originalFetch = window.fetch.bind(window);
    const testWindow = window as Window & {
      finishOlderPageRequest?: () => void;
      olderPageRequests?: number;
    };
    testWindow.olderPageRequests = 0;
    window.fetch = async (input, init): Promise<Response> => {
      const requestUrl =
        typeof input === 'string' || input instanceof URL
          ? new URL(input, window.location.href)
          : new URL(input.url);
      if (requestUrl.pathname === '/sessionData/fixture-active/view') {
        const response = await originalFetch(input, init);
        const view: unknown = await response.json();
        if (typeof view !== 'object' || view === null)
          throw new Error('missing session view');
        return Response.json({
          ...view,
          page: { ...fixture, oldest_cursor: 1, has_more: true },
        });
      }
      if (requestUrl.pathname !== '/sessionData/fixture-active/entries')
        return originalFetch(input, init);
      if (!requestUrl.searchParams.has('before'))
        return Response.json({ ...fixture, oldest_cursor: 1, has_more: true });

      const count = (testWindow.olderPageRequests ?? 0) + 1;
      testWindow.olderPageRequests = count;
      if (count > 1)
        return Response.json({
          items: [],
          oldest_cursor: 0,
          has_more: false,
        });
      return new Promise<Response>((resolve) => {
        testWindow.finishOlderPageRequest = () => {
          resolve(
            Response.json({
              items: null,
              oldest_cursor: 0,
              has_more: false,
            }),
          );
        };
      });
    };
  }, initialPage);

  await page.goto('/#/s/fixture-active');
  await expect(page.getByRole('button', { name: /load older/i })).toHaveCount(
    0,
  );

  const sentinel = page.locator('.load-sentinel');
  await sentinel.scrollIntoViewIfNeeded();
  await expect(
    page.getByRole('status', { name: 'loading older activity' }),
  ).toBeVisible();
  await page.evaluate(() => {
    window.scrollTo(0, document.body.scrollHeight);
  });
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          (window as Window & { olderPageRequests?: number })
            .olderPageRequests ?? 0,
      ),
    )
    .toBe(1);

  await page.evaluate(() => {
    const finish = (window as Window & { finishOlderPageRequest?: () => void })
      .finishOlderPageRequest;
    if (finish === undefined)
      throw new Error('the older page request did not start');
    finish();
  });
  const retry = page.getByRole('button', { name: 'retry' });
  await expect(retry).toBeVisible();
  await retry.click();
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          (window as Window & { olderPageRequests?: number })
            .olderPageRequests ?? 0,
      ),
    )
    .toBe(2);
  await expect(sentinel).toHaveCount(0);
  expect(failures).toEqual([]);
});

test('starts rewind target selection without opening a native menu', async ({
  page,
}) => {
  const failures = watchBrowserFailures(page);
  let nativeOpenRequests = 0;
  page.on('request', (request) => {
    if (request.url().includes('/controls/open-rewind'))
      nativeOpenRequests += 1;
  });
  await page.route('**/sessionData/fixture-active/view?*', async (route) => {
    const response = await route.fetch();
    const view: unknown = await response.json();
    if (!isRecord(view)) throw new Error('missing view');
    const value = view.snapshot;
    if (!isRecord(value) || !Array.isArray(value.actors))
      throw new Error('the session fixture has no actor list');
    const actors = value.actors.map((actor: unknown) =>
      isRecord(actor) && actor.actor_id === 'fixture-active:lead'
        ? { ...actor, status: 'awaiting_response' }
        : actor,
    );
    const body = { ...value, live: true, actors };
    await route.fulfill({ response, json: { ...view, snapshot: body } });
  });

  await page.goto('/#/s/fixture-active');
  const rewind = page.getByRole('button', { name: '↶ rewind' });
  await expect(rewind).toBeEnabled();
  await rewind.click();

  await expect(page.locator('.stream')).toHaveClass(/rwpick/);
  const target = page.getByRole('button', { name: 'Rewind to this message' });
  await target.click();
  await expect(target).toHaveAttribute('aria-expanded', 'true');
  await page.locator('.rwmenu').getByRole('button', { name: 'cancel' }).click();
  await expect(target).toHaveAttribute('aria-expanded', 'false');
  expect(nativeOpenRequests).toBe(0);
  expect(failures).toEqual([]);
});

test('shows no text input for a question that accepts no free text', async ({
  page,
}) => {
  const failures = watchBrowserFailures(page);
  await page.route('**/sessionData/fixture-active/view?*', async (route) => {
    const response = await route.fetch();
    const view: unknown = await response.json();
    if (!isRecord(view)) throw new Error('missing view');
    const value = view.page;
    if (!isRecord(value) || !Array.isArray(value.items))
      throw new Error('the entries fixture has no item list');
    const items = value.items.map((item: unknown) => {
      if (
        !isRecord(item) ||
        item.type !== 'question_asked' ||
        !isRecord(item.body) ||
        !Array.isArray(item.body.questions)
      )
        return item;
      const questions = item.body.questions.map((question: unknown) =>
        isRecord(question) ? { ...question, free_text: false } : question,
      );
      return { ...item, body: { ...item.body, questions } };
    });
    await route.fulfill({
      response,
      json: { ...view, page: { ...value, items } },
    });
  });

  await page.goto('/#/s/fixture-active');

  const card = page.locator('.askcard');
  await expect(card.locator('.askqtext')).toHaveText(
    'How should the old entry be retired?',
  );
  await expect(card.locator('button.askopt')).toHaveCount(2);
  await expect(card.locator('input.askother')).toHaveCount(0);
  expect(failures).toEqual([]);
});

test('preserves the session, agent, monitor, and statistics routes', async ({
  page,
}) => {
  const failures = watchBrowserFailures(page);
  await page.goto('/#/s/fixture-active');

  await expect(page.locator('.shead .proj')).toHaveText('Frontend parity work');
  await expect(page.locator('.askcard .askqtext')).toHaveText(
    'How should the old entry be retired?',
  );
  const recordedAnswer = page.locator('.msg.answer').filter({
    hasText: 'All 120',
  });
  await expect(recordedAnswer.locator('.ansqt')).toHaveText([
    'Which incidents do I close to Done?',
    'Add a comment on each closed incident?',
  ]);
  await expect(recordedAnswer).not.toContainText('you ▸ answered0All 120');
  await expect(page.locator('.rchip.rk-monitor')).toHaveText(/monitor/);
  await expect(page.locator('aside[aria-label="agents"]')).toHaveCount(0);
  await expect(
    page.getByRole('link', { name: /Audit the old router/ }),
  ).toHaveCount(0);
  await expect(page.getByRole('button', { name: '↶ rewind' })).toBeDisabled();
  await expect(page.getByRole('button', { name: '↶ rewind' })).toHaveAttribute(
    'title',
    'rewind: pick a message to restore to',
  );
  await expect(
    page.getByRole('button', { name: '◷ background' }),
  ).toBeDisabled();
  await expect(
    page.getByRole('button', { name: '◷ background' }),
  ).toHaveAttribute('title', "not supported by this session's tool");
  await expect(
    page.getByRole('link', { name: 'errors', exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText('The rewrite uses Svelte 5 with strict TypeScript'),
  ).toBeVisible();
  await expect(page).toHaveScreenshot('session-mirror.png', {
    fullPage: true,
    maxDiffPixelRatio: SCREENSHOT_MAX_DIFF_PIXEL_RATIO,
  });

  await page.getByRole('link', { name: /agents/ }).click();
  await page.getByRole('link', { name: /Audit the old router/ }).click();
  await expect(page).toHaveURL(/\/a\/fixture-active%3Aresearcher$/);
  await expect(page.locator('.shead .proj')).toHaveText(
    '◇ Audit the old router',
  );
  await expect(page.getByRole('link', { name: '← session' })).toBeVisible();
  await expect(page.getByRole('button', { name: /rename/ })).toHaveCount(0);
  await expect(page.locator('textarea.cinput')).toHaveCount(0);

  await page.getByRole('link', { name: /agents/ }).click();
  await expect(page).toHaveURL(/\/agents$/);
  await expect(page.locator('.shead .proj')).toHaveText('Frontend parity work');
  await expect(page.locator('.sgrid .actorId')).toHaveText(
    '◇ Audit the old router',
  );

  await page.getByRole('link', { name: /monitors/ }).click();
  await expect(page.getByText('frontend type checks')).toBeVisible();
  await page.getByRole('link', { name: /frontend type checks/ }).click();
  await expect(page.getByText('watching for changes')).toBeVisible();

  await page.goto('/#/stats');
  await expect(page.getByRole('heading', { name: 'Insights' })).toBeVisible();
  await expect(page.getByText('3 sessions all-time')).toBeVisible();
  await expectAccessible(page);
  expect(failures).toEqual([]);
});

test('shows all visible directories on focus and filters after input', async ({
  page,
}) => {
  const hiddenDirectory = '/work/hidden';
  await page.addInitScript(() => {
    Reflect.set(window, 'WebSocket', undefined);
    Object.defineProperty(window, 'EventSource', {
      configurable: true,
      value: undefined,
    });
  });
  await page.route('**/api/application', async (route) => {
    const response = await route.fetch();
    const application: unknown = await response.json();
    if (!isRecord(application) || !isRecord(application.preferences))
      throw new Error('the application fixture has no preferences');
    await route.fulfill({
      response,
      json: {
        ...application,
        preferences: {
          ...application.preferences,
          hidden_directories: {
            [hiddenDirectory]: FIXTURE_TIME / 1_000,
          },
        },
      },
    });
  });
  await page.route('**/sessionData/directories', async (route) => {
    await route.fulfill({
      json: ['/work/current', '/work/other', hiddenDirectory],
    });
  });

  await page.goto('/');
  await page.getByRole('button', { name: '+ session' }).click();
  const dialog = page.getByRole('dialog', { name: 'new session' });
  const directory = dialog.getByLabel('directory');

  await directory.focus();
  await expect(
    dialog.getByRole('option', { name: '/work/current' }),
  ).toBeVisible();
  await expect(
    dialog.getByRole('option', { name: '/work/other' }),
  ).toBeVisible();
  await expect(
    dialog.getByRole('option', { name: hiddenDirectory }),
  ).toHaveCount(0);

  await directory.fill('other');
  await expect(
    dialog.getByRole('option', { name: '/work/current' }),
  ).toHaveCount(0);
  await expect(
    dialog.getByRole('option', { name: '/work/other' }),
  ).toBeVisible();
});

test('keeps the new-session and resume-preview modal boundaries', async ({
  page,
}) => {
  const failures = watchBrowserFailures(page);
  await page.goto('/');
  const workingDirectory = fixtureWorkingDirectory;
  await page.getByRole('button', { name: '+ session' }).click();

  const dialog = page.getByRole('dialog', { name: 'new session' });
  await expect(dialog).toBeVisible();
  const directory = dialog.getByLabel('directory');
  await expect(directory).toHaveAttribute('autocomplete', 'off');
  await directory.fill(workingDirectory);
  await expect(
    dialog.getByRole('option', {
      name: workingDirectory.replace(/^\/Users\/[^/]+\//, '~/'),
      exact: true,
    }),
  ).toBeVisible();
  await dialog.getByText('fresh conversation').click();
  await expect(dialog.getByText('resume a conversation')).toBeVisible();
  const search = dialog.getByPlaceholder(
    'search all sessions in this directory…',
  );
  // The search reply renders the list again; focus a row only after it.
  const searched = page.waitForResponse(
    (response) =>
      response.url().includes('/api/resumable-sessions') &&
      new URL(response.url()).searchParams.get('search') === 'Frontend parity',
  );
  await search.fill('Frontend parity');
  await searched;
  const row = dialog
    .getByRole('option')
    .filter({ hasText: 'Frontend parity work' });
  await expect(row).toBeVisible();
  await row.focus();
  await page.keyboard.press('Space');

  const preview = page.getByRole('dialog', {
    name: 'Preview Frontend parity work',
  });
  await expect(preview).toBeVisible();
  await expect(preview.getByText('The rewrite uses Svelte 5')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(preview).toHaveCount(0);
  await expect(dialog).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);

  expect(failures).toEqual([]);
});

test('does not replace an unknown saved effort during resume', async ({
  page,
}) => {
  const launchBodies: Record<string, unknown>[] = [];
  await page.route('**/api/resumable-sessions?*', async (route) => {
    const response = await route.fetch();
    const document: unknown = await response.json();
    if (!Array.isArray(document) || !document.every(isRecord))
      throw new Error('resume response is not a list of objects');
    const rows = document;
    await route.fulfill({
      response,
      json: rows.map((row, index) =>
        index === 0 ? { ...row, effort: null } : row,
      ),
    });
  });
  await page.route('**/api/sessions', async (route) => {
    if (route.request().method() !== 'POST') {
      await route.fallback();
      return;
    }
    const body: unknown = route.request().postDataJSON();
    if (!isRecord(body)) throw new Error('launch request is not an object');
    launchBodies.push(body);
    await route.fulfill({
      status: 202,
      json: { status: 'started', window_id: 'resume-window', reason: null },
    });
  });

  await page.goto('/');
  const workingDirectory = fixtureWorkingDirectory;
  await page.getByRole('button', { name: '+ session' }).click();
  const dialog = page.getByRole('dialog', { name: 'new session' });
  await dialog.getByLabel('directory').fill(workingDirectory);
  await dialog.getByText('fresh conversation').click();
  const row = dialog.getByRole('option').first();
  await expect(row).toBeVisible();
  await row.click();
  await dialog
    .getByPlaceholder(/what should .* start on\?/)
    .fill('Resume without changing effort.');
  const launch = dialog.getByRole('button', { name: 'launch', exact: true });
  await expect(launch).toBeEnabled();
  await launch.click();

  await expect.poll(() => launchBodies.length).toBe(1);
  expect(launchBodies[0]?.effort).toBeNull();
  expect(launchBodies[0]?.resume_session_id).not.toBeNull();
});

test('expands the new-session prompt without an input scrollbar', async ({
  page,
}) => {
  await page.goto('/');
  await page.getByRole('button', { name: '+ session' }).click();

  const prompt = page
    .getByRole('dialog', { name: 'new session' })
    .getByPlaceholder(/what should .* start on\?/);
  await expect(prompt).toBeFocused();
  const initial = await prompt.boundingBox();
  expect(initial?.width).toBeGreaterThan(700);
  expect(initial?.height).toBeGreaterThan(150);
  await prompt.fill(
    Array.from(
      { length: 40 },
      (_, index) => `Initial prompt line ${String(index + 1)}.`,
    ).join('\n'),
  );

  const size = await prompt.evaluate((textarea) => ({
    clientHeight: textarea.clientHeight,
    overflowY: getComputedStyle(textarea).overflowY,
    scrollHeight: textarea.scrollHeight,
    viewportHeight: innerHeight,
  }));
  expect(size.clientHeight).toBeGreaterThan(size.viewportHeight * 0.4);
  expect(size.clientHeight).toBeGreaterThanOrEqual(size.scrollHeight);
  expect(size.overflowY).toBe('hidden');
  await expect(
    page.getByRole('button', { name: 'launch', exact: true }),
  ).toBeInViewport();
});

test('keeps the new session form within a phone screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('button', { name: '+ session' }).click();
  const dialog = page.getByRole('dialog', { name: 'new session' });
  await expect(dialog).toBeInViewport({ ratio: 1 });
  const prompt = dialog.getByRole('textbox', { name: /first prompt/ });
  await expect(prompt).toBeInViewport({ ratio: 1 });
  expect((await prompt.boundingBox())?.width).toBeGreaterThan(300);
});

async function openResumeList(page: Page) {
  await page.addInitScript(() => {
    const nativeFetch = window.fetch.bind(window);
    window.fetch = async (...arguments_) => {
      const input = arguments_[0];
      const requestUrl =
        input instanceof Request ? input.url : input.toString();
      const url = new URL(requestUrl, window.location.origin);
      if (url.pathname !== '/api/resumable-sessions')
        return nativeFetch(...arguments_);
      return new Response(
        JSON.stringify(
          Array.from({ length: 20 }, (_, index) => ({
            session_id: `history-${String(index)}`,
            title: `History ${String(index)}`,
            last_activity_at: 100 - index,
            active: false,
            harness: 'codex',
            model: null,
            effort: null,
            account: null,
          })),
        ),
        { headers: { 'Content-Type': 'application/json' } },
      );
    };
  });
  await page.goto('/');
  await page.getByRole('button', { name: '+ session' }).click();
  const dialog = page.getByRole('dialog', { name: 'new session' });
  await dialog.getByText('fresh conversation').click();
  const search = dialog.getByPlaceholder(
    'search all sessions in this directory…',
  );
  const list = dialog.getByRole('listbox', { name: 'sessions to resume' });
  await expect(list.getByRole('option')).toHaveCount(20);

  return { search, list };
}

test('scrolling the resume list keeps the form and row colors stable', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  const { list } = await openResumeList(page);
  await list.hover();
  const top = () => list.evaluate((node) => node.getBoundingClientRect().top);
  const initialTop = await top();
  await page.mouse.wheel(0, 120);
  await expect
    .poll(() => list.evaluate((node) => node.scrollTop))
    .toBeGreaterThan(0);
  const highlighted = list.locator('.nsresrow:not(.sel):hover');
  await expect(highlighted).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
  await expect(list).toHaveCSS('overscroll-behavior-y', 'none');
  await page.mouse.wheel(0, 2000);
  await expect
    .poll(() =>
      list.evaluate(
        (node) => node.scrollHeight - node.clientHeight - node.scrollTop,
      ),
    )
    .toBeLessThan(1);
  await page.mouse.wheel(0, 240);
  await page.evaluate(
    () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() =>
          requestAnimationFrame(() => {
            resolve();
          }),
        ),
      ),
  );
  expect(await top()).toBe(initialTop);
});

test('keeps the active resume row visible during keyboard navigation', async ({
  page,
}) => {
  const failures = watchBrowserFailures(page);
  const { search, list } = await openResumeList(page);
  for (let index = 0; index < 12; index += 1) await search.press('ArrowDown');

  const active = list.locator('.nsresrow.sel');
  await expect(active).toHaveAttribute('data-session-id', 'history-12');
  const position = await active.evaluate((row) => {
    const list = row.parentElement;
    if (list === null) throw new Error('resume list is missing');
    const listBounds = list.getBoundingClientRect();
    const rowBounds = row.getBoundingClientRect();
    return {
      scrollTop: list.scrollTop,
      listTop: listBounds.top,
      listBottom: listBounds.bottom,
      rowTop: rowBounds.top,
      rowBottom: rowBounds.bottom,
    };
  });
  expect(position.scrollTop).toBeGreaterThan(0);
  expect(position.rowTop).toBeGreaterThanOrEqual(position.listTop - 1);
  expect(position.rowBottom).toBeLessThanOrEqual(position.listBottom + 1);
  expect(failures).toEqual([]);
});
