import { expect, test } from './fixtures';

test('shares a socket, opens a session before Git, and resumes without a new page', async ({
  page,
  request,
}) => {
  const sockets: string[] = [];
  const commands: string[] = [];
  const reads: string[] = [];
  page.on('websocket', (socket) => {
    sockets.push(socket.url());
    socket.on('framesent', ({ payload }) => commands.push(payload.toString()));
  });
  page.on('request', (read) => {
    if (read.method() === 'GET') reads.push(new URL(read.url()).pathname);
  });
  let finish = (): void => undefined;
  const waiting = new Promise<void>((resolve) => {
    finish = resolve;
  });
  await page.route('**/sessionData/*/repository', async (route) => {
    await waiting;
    await route.continue();
  });
  await page.goto('/');
  await page
    .locator('.scard')
    .filter({ hasText: 'Frontend parity work' })
    .click();
  await expect(page.locator('.stream > :not(.waiting)').first()).toBeVisible();
  await expect(page.locator('.vmode').first()).toBeEnabled();
  await expect(page.locator('.shead .gitchip')).toHaveCount(0);
  finish();
  await expect(page.locator('.shead .gitchip')).toContainText('main');
  const sessions = () =>
    commands.filter((message) => message.includes('"kind":"session"'));
  expect(sessions()).toHaveLength(1);
  const first = sessions()[0];
  expect(first).toContain('"after_entry":');
  const toggle = async (state: DocumentVisibilityState) => {
    await page.evaluate((value) => {
      Object.defineProperty(document, 'visibilityState', {
        configurable: true,
        value,
      });
      document.dispatchEvent(new Event('visibilitychange'));
    }, state);
  };
  await toggle('hidden');
  await expect
    .poll(() => commands.some((message) => message.includes('"kind":"close"')))
    .toBe(true);
  const draft = await request.post(
    '/api/sessions/fixture-active/application/composer-draft',
    {
      data: {
        text: 'draft from another tab',
        origin: 'browser-two',
        sequence: Date.now(),
      },
    },
  );
  expect(draft.ok()).toBe(true);
  await toggle('visible');
  await expect.poll(() => sessions().length).toBe(2);
  expect(sessions()[1]).toContain('"reset_on_backlog":true');
  await expect(page.getByRole('textbox', { name: 'message' })).toHaveValue(
    'draft from another tab',
  );
  expect(sockets).toHaveLength(1);
  expect(sockets[0]).toMatch(/\/api\/live$/);
  expect(reads.filter((path) => path.endsWith('/view'))).toHaveLength(1);
  expect(
    reads.filter(
      (path) =>
        path.endsWith('/application') ||
        path.endsWith('/stream') ||
        path.endsWith('/related-scopes'),
    ),
  ).toEqual([]);
});
