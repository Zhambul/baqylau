import { expect, test } from './fixtures';

test('hides a harness until the user selects it again', async ({
  page,
  browser,
  fixtureBaseURL,
}) => {
  await page.goto('/');
  await expect(page.getByText('2 sessions')).toBeVisible();
  const settings = page.getByRole('button', { name: 'Settings' });
  await settings.click();
  const codex = page.getByRole('checkbox', { name: 'Codex' });
  const other = await browser.newPage();
  await other.goto(fixtureBaseURL);
  await expect(other.getByText('2 sessions')).toBeVisible();
  await codex.uncheck();
  await expect(other.getByText('no sessions recorded yet')).toBeVisible();
  await page.reload();
  await expect(codex).not.toBeChecked();
  await page.goto('/#/s/fixture-active');
  await expect(page.getByText('no sessions recorded yet')).toBeVisible();
  await page.getByRole('button', { name: '+ session', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'new session' });
  await dialog.getByRole('button', { name: 'harness', exact: true }).click();
  await expect(
    dialog.getByRole('option', { name: 'Claude Code' }),
  ).toBeVisible();
  await expect(dialog.getByRole('option', { name: 'Codex' })).toHaveCount(0);
  await dialog.getByRole('option', { name: 'Claude Code' }).click();
  await dialog.getByRole('button', { name: 'cancel', exact: true }).click();
  await settings.click();
  await codex.check();
  await expect(other.getByText('2 sessions')).toBeVisible();
  await other.close();
  await page.goto('/#/');
  await expect(page.getByText('2 sessions')).toBeVisible();
});
