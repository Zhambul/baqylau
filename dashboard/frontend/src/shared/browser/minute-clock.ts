import { createSubscriber } from 'svelte/reactivity';

const MINUTE_MS = 60_000;

// One timer for all readers. It runs only while a template or an effect
// reads the clock.
const subscribe = createSubscriber((update) => {
  const timer = setInterval(update, MINUTE_MS);
  return () => {
    clearInterval(timer);
  };
});

/**
 * The wall time in seconds. A template or an effect that reads it runs again
 * each minute, so that a countdown in minutes stays correct.
 */
export function minuteClock(): number {
  subscribe();
  return Date.now() / 1_000;
}
