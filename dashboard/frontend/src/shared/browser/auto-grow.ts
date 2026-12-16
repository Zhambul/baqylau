import type { Action } from 'svelte/action';

function resizeTextArea(textarea: HTMLTextAreaElement): void {
  textarea.style.height = 'auto';
  textarea.style.height = `${String(textarea.scrollHeight)}px`;
}

export const autoGrow: Action<HTMLTextAreaElement, string> = (textarea) => {
  // Let the browser size the field without a forced layout on each edit.
  if (CSS.supports('field-sizing', 'content')) {
    textarea.style.setProperty('field-sizing', 'content');
    return;
  }

  let measuredValue: string;
  function resize(): void {
    resizeTextArea(textarea);
    measuredValue = textarea.value;
  }

  let width = textarea.clientWidth;
  const observer =
    typeof ResizeObserver === 'function'
      ? new ResizeObserver(() => {
          const nextWidth = textarea.clientWidth;
          if (nextWidth === width) return;
          width = nextWidth;
          resize();
        })
      : null;

  textarea.addEventListener('input', resize);
  observer?.observe(textarea);
  resize();

  return {
    update(value): void {
      // The input event already measured a local edit.
      if (value !== measuredValue) resize();
    },
    destroy(): void {
      textarea.removeEventListener('input', resize);
      observer?.disconnect();
    },
  };
};
