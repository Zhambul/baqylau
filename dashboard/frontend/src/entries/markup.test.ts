import { describe, expect, it } from 'vitest';

import {
  ansiHtml,
  markdownHtml,
  plainTextHtml,
  sourceHtml,
  unifiedDiffHtml,
} from './markup';

describe('trusted entry markup', () => {
  it('escapes plain text', () => {
    expect(plainTextHtml('<script>alert(1)</script>').value).toBe(
      '<p class="plain-text">&lt;script&gt;alert(1)&lt;/script&gt;</p>',
    );
  });

  it('renders supported markdown without trusting raw HTML', () => {
    const rendered = markdownHtml(
      '# Heading\n\n**bold** and [safe](https://example.com)\n\n<img src=x>',
    ).value;

    expect(rendered).toContain('<h3>Heading</h3>');
    expect(rendered).toContain('<strong>bold</strong>');
    expect(rendered).toContain('href="https://example.com"');
    expect(rendered).toContain('&lt;img src=x&gt;');
    expect(rendered).not.toContain('<img');
  });

  it('does not make non-http links active', () => {
    expect(markdownHtml('[bad](javascript:alert(1))').value).not.toContain(
      'href=',
    );
  });

  it('highlights a complete Java block and keeps inline code separate', () => {
    const rendered = markdownHtml(
      'Use `getId()`.\n\n```Java\n/* first\n   second */\npublic String getId() { return "<id>"; }\n```',
    ).value;

    expect(rendered).toContain('<code>getId()</code>');
    expect(rendered).toContain(
      '<pre class="md-code"><code class="language-java">',
    );
    expect(rendered).toContain(
      '<span class="token comment">/* first\n   second */</span>',
    );
    expect(rendered).toContain('<span class="token keyword">public</span>');
    expect(rendered).toContain('<span class="token function">getId</span>');
    expect(rendered).not.toContain('<id>');
  });

  it('marks removed and added lines in a diff without a hunk header', () => {
    const diff = '- old()\n+ new()';
    const rendered = markdownHtml(`~~~diff\n${diff}\n~~~`).value;
    const code = new DOMParser()
      .parseFromString(rendered, 'text/html')
      .querySelector('pre code');

    expect(code?.textContent).toBe(diff);
    expect(code?.querySelector('.deleted')?.textContent).toBe('- old()\n');
    expect(code?.querySelector('.inserted')?.textContent).toBe('+ new()');
  });

  it('keeps unknown and unlabelled blocks as escaped text', () => {
    for (const language of ['', 'unknown', 'constructor']) {
      const rendered = markdownHtml(
        '```' +
          language +
          '\n  <script>**raw** & safe</script>\n```\n\n**After**',
      ).value;

      expect(rendered).toBe(
        '<pre class="md-code"><code>  &lt;script&gt;**raw** &amp; safe&lt;/script&gt;</code></pre><p><strong>After</strong></p>',
      );
    }
  });

  it('uses the language before fence metadata and ignores shorter fences', () => {
    const rendered = markdownHtml(
      '````ts title="sample.ts"\nconst value = true;\n```\n````',
    ).value;

    expect(rendered).toContain('<span class="token keyword">const</span>');
    expect(rendered).not.toContain('sample.ts');
    const page = new DOMParser().parseFromString(rendered, 'text/html');
    expect(page.querySelector('code')?.textContent).toBe(
      'const value = true;\n```',
    );
  });

  it('keeps inline code in a link label', () => {
    const rendered = markdownHtml(
      'See [`markup.ts:42`](https://example.com/markup.ts#L42) and [the `foo()` docs](https://example.com).',
    ).value;

    expect(rendered).toContain('><code>markup.ts:42</code></a>');
    expect(rendered).toContain('>the <code>foo()</code> docs</a>');
  });

  it('ends a bare link at the end of bold and italic text', () => {
    const rendered = markdownHtml(
      '**See https://example.com/docs** and *https://example.com/more*',
    ).value;

    expect(rendered).toContain('href="https://example.com/docs"');
    expect(rendered).toContain('href="https://example.com/more"');
  });

  it('escapes ANSI text while retaining supported terminal styles', () => {
    const rendered = ansiHtml('\u001b[31mred <tag>\u001b[0m plain').value;

    expect(rendered).toContain('color:var(--red)');
    expect(rendered).toContain('red &lt;tag&gt;');
    expect(rendered.endsWith(' plain')).toBe(true);
  });

  it('keeps indexed and true colors available when the theme changes', () => {
    const rendered = ansiHtml(
      '\u001b[38;5;22mgreen\u001b[38;2;0;51;153mblue\u001b[0m plain',
    ).value;
    const page = new DOMParser().parseFromString(rendered, 'text/html');
    const colors = Array.from(
      page.querySelectorAll<HTMLElement>('.ansi-rgb'),
      (span) => span.style.getPropertyValue('--ansi-rgb'),
    );
    expect(colors).toEqual(['rgb(0,95,0)', 'rgb(0,51,153)']);
    expect(page.body.textContent).toBe('greenblue plain');
  });

  it('renders source and unified diffs with escaped content', () => {
    expect(sourceHtml('first\n<tag>\n', 'notes.txt').value).toContain(
      '<span class="ln">2</span><span class="tx">&#x3C;tag></span>',
    );
    const diff = unifiedDiffHtml(
      '@@ -1,1 +1,1 @@\n-old <tag>\n+new <tag>\n',
      'notes.txt',
    ).value;
    expect(diff).toContain('class="dl removed"');
    expect(diff).toContain('class="dl added"');
    expect(diff).toContain('aria-label="removed line 1"');
    expect(diff).toContain('aria-label="added line 1"');
    expect(diff).toContain('<span class="dm" aria-hidden="true">−</span>');
    expect(diff).toContain('<span class="dm" aria-hidden="true">+</span>');
    expect(diff).toContain('&#x3C;tag>');
    expect(diff).not.toContain('<tag>');
  });

  it('keeps a diff line that starts like a file header', () => {
    const diff = unifiedDiffHtml(
      '--- a/schema.sql\n+++ b/schema.sql\n@@ -1,4 +1,4 @@\n CREATE TABLE t (\n--- the old id column\n-  id INT,\n+++ count;\n+  id BIGINT,\n );\n',
      'notes.txt',
    ).value;

    expect(diff).toContain('aria-label="removed line 2"');
    expect(diff).toContain('-- the old id column');
    expect(diff).toContain('aria-label="removed line 3"');
    expect(diff).toContain('aria-label="added line 2"');
    expect(diff).toContain('++ count;');
    expect(diff).toContain('aria-label="added line 3"');
  });

  it('colors source and diff code from the file path', () => {
    const source = sourceHtml(
      'const ready: boolean = true;\n',
      'frontend/state.ts',
    ).value;
    const diff = unifiedDiffHtml(
      '@@ -1,1 +1,1 @@\n-const ready = false;\n+const ready = true;\n',
      'frontend/state.ts',
    ).value;

    expect(source).toContain('<span class="token keyword">const</span>');
    expect(source).toContain('<span class="token boolean">true</span>');
    expect(diff).toContain('<span class="token keyword">const</span>');
    expect(diff).toContain('<mark class="changed">fals</mark>');
    expect(diff).toContain('<mark class="changed">tru</mark>');
  });

  it('colors script lines from a Svelte diff', () => {
    const diff = unifiedDiffHtml(
      '@@ -1,1 +1,1 @@\n-let open = false;\n+let open = true;\n',
      'frontend/App.svelte',
    ).value;

    expect(diff).toContain('<span class="token keyword">let</span>');
    expect(diff).toContain(
      '<span class="token boolean"><mark class="changed">tru</mark>e</span>',
    );
  });

  it('keeps the numbers of a loose ordered list', () => {
    const rendered = markdownHtml(
      '1. **First finding.**\n\n   Detail of the first finding.\n\n2. **Second finding.**\n\n   Detail.\n\n3. **Third finding.**',
    ).value;

    expect(rendered).toBe(
      '<ol><li><strong>First finding.</strong><p>Detail of the first finding.</p></li><li><strong>Second finding.</strong><p>Detail.</p></li><li><strong>Third finding.</strong></li></ol>',
    );
  });

  it('keeps the first number of an ordered list', () => {
    expect(
      markdownHtml('Steps that are left:\n\n4. Deploy.\n5. Verify.').value,
    ).toBe(
      '<p>Steps that are left:</p><ol start="4"><li>Deploy.</li><li>Verify.</li></ol>',
    );
  });

  it('ends a list at a line that is not indented', () => {
    expect(markdownHtml('- one\n- two\n\nAfter the list.').value).toBe(
      '<ul><li>one</li><li>two</li></ul><p>After the list.</p>',
    );
  });

  it('starts a table directly after a line of text', () => {
    expect(
      markdownHtml('Checks:\n| Question | Result |\n|---|---|\n| Skills | 13 |')
        .value,
    ).toBe(
      '<p>Checks:</p><table><thead><tr><th>Question</th><th>Result</th></tr></thead><tbody><tr><td>Skills</td><td>13</td></tr></tbody></table>',
    );
  });
});
