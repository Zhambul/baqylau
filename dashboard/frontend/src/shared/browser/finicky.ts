import { isIPad } from './device';

export function openWithFinicky(
  event: MouseEvent,
  location: Pick<Location, 'origin' | 'assign'> = window.location,
): void {
  if (
    event.defaultPrevented ||
    event.button !== 0 ||
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey ||
    !(event.target instanceof Element)
  )
    return;

  const link = event.target.closest('a[href]');
  if (
    !(link instanceof HTMLAnchorElement) ||
    link.hasAttribute('download') ||
    (link.protocol !== 'https:' && link.protocol !== 'http:') ||
    link.origin === location.origin ||
    !navigator.userAgent.includes('Macintosh') ||
    isIPad()
  )
    return;

  // Finicky expects the full URL in standard Base64. Keep the link intact for copying.
  event.preventDefault();
  location.assign(`finicky://open/${btoa(link.href)}`);
}
