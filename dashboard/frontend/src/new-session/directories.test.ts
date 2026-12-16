import { expect, test } from 'vitest';

import {
  commonHome,
  directoryLabel,
  directoryPath,
  isSuggestedDirectory,
} from './directories';

test('only exclude tmp and private at the root', () => {
  expect(
    [
      '/tmp',
      '/tmp/a',
      '/private',
      '/private/var/a',
      '/tmp2',
      '/work/private',
    ].filter(isSuggestedDirectory),
  ).toEqual(['/tmp2', '/work/private']);
});

test('keep the full path when the user edits a short path', () => {
  const home = commonHome(['/Users/alex/code', '/work']);
  expect(directoryLabel('/Users/alex', home)).toBe('~');
  expect(directoryLabel('/Users/alex/code', home)).toBe('~/code');
  expect(directoryPath('~/code/app', home)).toBe('/Users/alex/code/app');
  expect(directoryLabel('/Users/alexa/code', home)).toBe('/Users/alexa/code');
  expect(commonHome(['/Users/alex', '/Users/sam'])).toBe('');
});
